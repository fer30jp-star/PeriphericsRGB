use crate::paths;
use serde_json::{json, Value};
use std::hash::{BuildHasher, Hasher, RandomState};
use std::io::{self, BufRead, Write};
use std::fs::{File, OpenOptions};
use std::net::{Ipv4Addr, SocketAddr};
pub use std::net::{TcpListener as Listener, TcpStream as Stream};
use std::os::windows::fs::OpenOptionsExt;
use std::sync::OnceLock;
use std::time::Duration;

static TOKEN: OnceLock<String> = OnceLock::new();
/// Open while the service lives (see [`own_file`]).
static OWNED: OnceLock<File> = OnceLock::new();

const SHARING_VIOLATION: i32 = 32;

/// The file only one service can have. Clients may read it, a second service cannot open
/// it, and Windows deletes it when this process ends in any way, so what it says about
/// the port is never old.
fn own_file(path: &std::path::Path) -> io::Result<File> {
    const FILE_SHARE_READ_DELETE: u32 = 1 | 4;
    const FILE_FLAG_DELETE_ON_CLOSE: u32 = 0x0400_0000;
    OpenOptions::new()
        .write(true)
        .create(true)
        .truncate(true)
        .share_mode(FILE_SHARE_READ_DELETE)
        .custom_flags(FILE_FLAG_DELETE_ON_CLOSE)
        .open(path)
        .map_err(|e| if e.raw_os_error() == Some(SHARING_VIOLATION) { io::Error::new(io::ErrorKind::AddrInUse, "ya está corriendo") } else { e })
}

pub fn bind() -> io::Result<Listener> {
    let path = paths::socket_path();
    if let Some(dir) = path.parent() {
        std::fs::create_dir_all(dir)?;
    }
    let mut file = own_file(&path)?;
    let listener = Listener::bind((Ipv4Addr::LOCALHOST, 0))?;
    // Every RandomState of a new thread is seeded by the system's random generator.
    let token: String = (0..4)
        .map(|_| std::thread::spawn(|| RandomState::new().build_hasher().finish()).join().unwrap_or(0))
        .map(|n| format!("{n:016x}"))
        .collect();
    file.write_all(json!({ "port": listener.local_addr()?.port(), "token": token }).to_string().as_bytes())?;
    let _ = OWNED.set(file);
    let _ = TOKEN.set(token);
    Ok(listener)
}

pub fn check_client(input: &mut impl BufRead) -> io::Result<()> {
    let mut line = String::new();
    input.read_line(&mut line)?;
    match TOKEN.get() {
        Some(t) if line.trim_end() == t => Ok(()),
        _ => Err(io::Error::from(io::ErrorKind::PermissionDenied)),
    }
}

pub fn connect() -> io::Result<Stream> {
    let v: Value = serde_json::from_str(&std::fs::read_to_string(paths::socket_path())?)?;
    let port = v["port"].as_u64().unwrap_or(0) as u16;
    let addr = SocketAddr::from((Ipv4Addr::LOCALHOST, port));
    let mut s = Stream::connect_timeout(&addr, Duration::from_secs(2))?;
    s.set_read_timeout(Some(Duration::from_secs(10)))?;
    writeln!(s, "{}", v["token"].as_str().unwrap_or(""))?;
    Ok(s)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Two services at once would fight over the keyboards, and an old file would make
    /// every client wait for a port nobody listens on.
    #[test]
    fn one_owner_and_no_leftovers() {
        let path = std::env::temp_dir().join(format!("periphericsrgb-ipc-test-{}.json", std::process::id()));
        std::fs::write(&path, "left by a crash, longer than what comes next").unwrap();
        let mut first = own_file(&path).unwrap();
        first.write_all(b"new").unwrap();
        assert_eq!(own_file(&path).unwrap_err().kind(), io::ErrorKind::AddrInUse);
        assert_eq!(std::fs::read_to_string(&path).unwrap(), "new");
        drop(first);
        assert!(!path.exists());
        own_file(&path).unwrap();
    }
}
