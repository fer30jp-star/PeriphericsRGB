//! hidraw. Feature reports go through HIDIOCSFEATURE/HIDIOCGFEATURE,
//! output reports through write(2): a firmware silently ignores the wrong type.
//!
//! With PERIPHERICSRGB_HW_BRIDGE set, the same calls go through `scripts/hw_bridge.py`
//! (request files in a folder), for code that runs without device access.

use super::{hex, parse_descriptor, unhex, Node, ReportInfo};
use std::fs::{File, OpenOptions};
use std::io::{self, Read, Write};
use std::os::unix::fs::OpenOptionsExt;
use std::os::unix::io::AsRawFd;
use std::path::{Path, PathBuf};
use std::time::{Duration, Instant};

pub fn nodes() -> Vec<Node> {
    let mut out = Vec::new();
    let Ok(dir) = std::fs::read_dir("/sys/class/hidraw") else { return out };
    let mut entries: Vec<_> = dir.flatten().map(|e| e.file_name().to_string_lossy().to_string()).collect();
    entries.sort();
    for name in entries {
        let Ok(uevent) = std::fs::read_to_string(format!("/sys/class/hidraw/{name}/device/uevent")) else { continue };
        let get = |k: &str| uevent.lines().find_map(|l| l.strip_prefix(k)).unwrap_or("").to_string();
        let id = get("HID_ID=");
        let parts: Vec<&str> = id.split(':').collect();
        if parts.len() < 3 {
            continue;
        }
        let (Ok(vid), Ok(pid)) = (u32::from_str_radix(parts[1], 16), u32::from_str_radix(parts[2], 16)) else { continue };
        out.push(Node { path: format!("/dev/{name}"), vid: vid as u16, pid: pid as u16, name: get("HID_NAME=") });
    }
    out
}

pub fn node_reports(node: &str) -> Vec<ReportInfo> {
    let name = Path::new(node).file_name().and_then(|n| n.to_str()).unwrap_or("");
    std::fs::read(format!("/sys/class/hidraw/{name}/device/report_descriptor"))
        .map(|d| parse_descriptor(&d))
        .unwrap_or_default()
}

fn bridge_dir() -> Option<PathBuf> {
    std::env::var_os("PERIPHERICSRGB_HW_BRIDGE").map(PathBuf::from)
}

pub fn node_exists(path: &str) -> bool {
    if path.is_empty() {
        return false;
    }
    if bridge_dir().is_some() {
        let name = Path::new(path).file_name().and_then(|n| n.to_str()).unwrap_or("");
        return Path::new(&format!("/sys/class/hidraw/{name}")).exists();
    }
    Path::new(path).exists()
}

const fn ioc_feature(nr: u64, len: usize) -> u64 {
    (3 << 30) | ((len as u64) << 16) | ((b'H' as u64) << 8) | nr
}

enum Inner {
    Local(File),
    Bridge(PathBuf),
}

pub struct Hid {
    path: String,
    inner: Inner,
}

impl Hid {
    pub fn open(path: &str) -> io::Result<Hid> {
        let inner = match bridge_dir() {
            Some(dir) => Inner::Bridge(dir),
            None => Inner::Local(
                OpenOptions::new().read(true).write(true).custom_flags(libc::O_NONBLOCK).open(path)?,
            ),
        };
        Ok(Hid { path: path.to_string(), inner })
    }

    /// SET_REPORT(Feature): `payload` padded/truncated to `size`.
    pub fn send_feature(&mut self, report_id: u8, payload: &[u8], size: usize) -> io::Result<()> {
        let mut buf = vec![0u8; size + 1];
        buf[0] = report_id;
        let n = payload.len().min(size);
        buf[1..1 + n].copy_from_slice(&payload[..n]);
        match &self.inner {
            Inner::Bridge(dir) => bridge(dir, &self.path, "send_feature", Some(&buf[1..]), 0.0).map(|_| ()),
            Inner::Local(f) => {
                let r = unsafe { libc::ioctl(f.as_raw_fd(), ioc_feature(6, buf.len()) as _, buf.as_mut_ptr()) };
                if r < 0 { Err(io::Error::last_os_error()) } else { Ok(()) }
            }
        }
    }

    /// GET_REPORT(Feature): the payload, without the report ID byte.
    pub fn get_feature(&mut self, report_id: u8, size: usize) -> io::Result<Vec<u8>> {
        match &self.inner {
            Inner::Bridge(dir) => bridge(dir, &self.path, "get_feature", None, 0.0).map(|d| d.unwrap_or_default()),
            Inner::Local(f) => {
                let mut buf = vec![0u8; size + 1];
                buf[0] = report_id;
                let r = unsafe { libc::ioctl(f.as_raw_fd(), ioc_feature(7, buf.len()) as _, buf.as_mut_ptr()) };
                if r < 0 {
                    return Err(io::Error::last_os_error());
                }
                let n = (r as usize).clamp(1, buf.len());
                Ok(buf[1..n].to_vec())
            }
        }
    }

    /// Output report; `report` starts with the report ID.
    pub fn write_output(&mut self, report: &[u8]) -> io::Result<()> {
        match &mut self.inner {
            Inner::Bridge(dir) => bridge(dir, &self.path, "write_output", Some(report), 0.0).map(|_| ()),
            Inner::Local(f) => f.write_all(report),
        }
    }

    /// Next input report, or None after `timeout`.
    pub fn read_input(&mut self, timeout: Duration) -> io::Result<Option<Vec<u8>>> {
        match &mut self.inner {
            Inner::Bridge(dir) => bridge(dir, &self.path, "read_reply", None, timeout.as_secs_f64()),
            Inner::Local(f) => {
                let mut pfd = libc::pollfd { fd: f.as_raw_fd(), events: libc::POLLIN, revents: 0 };
                let ms = timeout.as_millis().min(i32::MAX as u128) as i32;
                let r = unsafe { libc::poll(&mut pfd, 1, ms) };
                if r <= 0 {
                    return Ok(None);
                }
                let mut buf = [0u8; 65];
                match f.read(&mut buf) {
                    Ok(n) => Ok(Some(buf[..n].to_vec())),
                    Err(e) if e.kind() == io::ErrorKind::WouldBlock => Ok(None),
                    Err(e) => Err(e),
                }
            }
        }
    }
}

fn bridge(dir: &Path, node: &str, op: &str, data: Option<&[u8]>, timeout: f64) -> io::Result<Option<Vec<u8>>> {
    let name = format!(
        "{:020}-{}.json",
        std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_nanos()).unwrap_or(0),
        std::process::id()
    );
    let mut req = serde_json::json!({ "op": op, "node": node });
    if let Some(d) = data {
        req["data"] = serde_json::Value::String(hex(d));
    }
    if op == "read_reply" {
        req["timeout"] = serde_json::json!(timeout);
    }
    let tmp = dir.join(format!("tmp-{name}"));
    std::fs::write(&tmp, req.to_string())?;
    std::fs::rename(&tmp, dir.join(format!("req-{name}")))?;
    let resp_path = dir.join(format!("resp-{name}"));
    let deadline = Instant::now() + Duration::from_secs_f64(3.0 + timeout);
    while !resp_path.exists() {
        if Instant::now() > deadline {
            return Err(io::Error::new(io::ErrorKind::TimedOut, "hw_bridge no responde"));
        }
        std::thread::sleep(Duration::from_micros(500));
    }
    let resp: serde_json::Value = serde_json::from_str(&std::fs::read_to_string(&resp_path)?)
        .map_err(|e| io::Error::new(io::ErrorKind::InvalidData, e))?;
    let _ = std::fs::remove_file(&resp_path);
    if resp["ok"] != true {
        return Err(io::Error::other(format!("hw_bridge: {}", resp["error"])));
    }
    Ok(resp["data"].as_str().map(unhex))
}


#[cfg(test)]
mod tests {
    #[test]
    fn ioctl_number() {
        assert_eq!(super::ioc_feature(6, 65), 0xC0414806);
    }
}
