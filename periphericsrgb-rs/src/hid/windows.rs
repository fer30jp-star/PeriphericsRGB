//! Windows: hidapi (its pure Rust backend).

use super::{parse_descriptor, Kind, Node, ReportInfo};
use hidapi::{HidApi, HidDevice};
use std::ffi::CString;
use std::io;
use std::sync::{Mutex, OnceLock};
use std::time::Duration;

fn err(e: hidapi::HidError) -> io::Error {
    io::Error::other(e.to_string())
}

fn with_api<T>(f: impl FnOnce(&mut HidApi) -> Result<T, hidapi::HidError>) -> io::Result<T> {
    static API: OnceLock<Result<Mutex<HidApi>, String>> = OnceLock::new();
    match API.get_or_init(|| HidApi::new().map(Mutex::new).map_err(|e| e.to_string())) {
        Ok(api) => f(&mut api.lock().unwrap()).map_err(err),
        Err(e) => Err(io::Error::other(e.clone())),
    }
}

fn open(path: &str) -> io::Result<HidDevice> {
    let c = CString::new(path).map_err(|e| io::Error::new(io::ErrorKind::InvalidInput, e))?;
    with_api(|api| api.open_path(&c))
}

pub fn nodes() -> Vec<Node> {
    let mut v: Vec<Node> = with_api(|api| {
        api.reset_devices()?;
        api.add_devices(0, 0)?;
        Ok(api
            .device_list()
            .filter_map(|d| {
                Some(Node {
                    path: d.path().to_str().ok()?.to_string(),
                    vid: d.vendor_id(),
                    pid: d.product_id(),
                    name: d.product_string().filter(|s| !s.is_empty()).unwrap_or("Teclado RGB").to_string(),
                })
            })
            .collect())
    })
    .unwrap_or_default();
    v.sort_by(|a, b| a.path.cmp(&b.path));
    v.dedup_by(|a, b| a.path == b.path);
    v
}

pub fn node_reports(path: &str) -> Vec<ReportInfo> {
    let mut buf = [0u8; hidapi::MAX_REPORT_DESCRIPTOR_SIZE];
    open(path)
        .and_then(|d| d.get_report_descriptor(&mut buf).map_err(err))
        .map(|n| parse_descriptor(&buf[..n]))
        .unwrap_or_default()
        .into_iter()
        // The rebuilt descriptor may express sizes differently for what is the same report.
        .map(|r| if r.kind == Kind::Output && r.usage_page == 0xFF1C { ReportInfo { size: r.size.max(63), ..r } } else { r })
        .collect()
}

pub fn node_exists(path: &str) -> bool {
    !path.is_empty() && open(path).is_ok()
}

pub struct Hid(HidDevice);

impl Hid {
    pub fn open(path: &str) -> io::Result<Hid> {
        open(path).map(Hid)
    }

    /// SET_REPORT(Feature): `payload` padded/truncated to `size`.
    pub fn send_feature(&mut self, report_id: u8, payload: &[u8], size: usize) -> io::Result<()> {
        let mut buf = vec![0u8; size + 1];
        buf[0] = report_id;
        let n = payload.len().min(size);
        buf[1..1 + n].copy_from_slice(&payload[..n]);
        self.0.send_feature_report(&buf).map_err(err)
    }

    /// GET_REPORT(Feature): the payload, without the report ID byte.
    pub fn get_feature(&mut self, report_id: u8, size: usize) -> io::Result<Vec<u8>> {
        let mut buf = vec![0u8; size + 1];
        buf[0] = report_id;
        let n = self.0.get_feature_report(&mut buf).map_err(err)?.clamp(1, buf.len());
        Ok(buf[1..n].to_vec())
    }

    /// Output report; `report` starts with the report ID.
    pub fn write_output(&mut self, report: &[u8]) -> io::Result<()> {
        self.0.write(report).map(|_| ()).map_err(err)
    }

    /// Next input report, or None after `timeout`.
    pub fn read_input(&mut self, timeout: Duration) -> io::Result<Option<Vec<u8>>> {
        let mut buf = [0u8; 65];
        let n = self.0.read_timeout(&mut buf, timeout.as_millis().min(i32::MAX as u128) as i32).map_err(err)?;
        Ok((n > 0).then(|| buf[..n].to_vec()))
    }
}
