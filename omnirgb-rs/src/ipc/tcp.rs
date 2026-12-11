use crate::paths;
use serde_json::{json, Value};
use std::hash::{BuildHasher, Hasher, RandomState};
use std::io::{self, BufRead, Write};
use std::net::{Ipv4Addr, SocketAddr, TcpListener};
pub use std::net::TcpStream as Stream;
use std::sync::OnceLock;
use std::time::Duration;

static TOKEN: OnceLock<String> = OnceLock::new();

pub fn bind() -> io::Result<TcpListener> {
    let listener = TcpListener::bind((Ipv4Addr::LOCALHOST, 0))?;
    // Every RandomState of a new thread is seeded by the system's random generator.
    let token: String = (0..4)
        .map(|_| std::thread::spawn(|| RandomState::new().build_hasher().finish()).join().unwrap_or(0))
        .map(|n| format!("{n:016x}"))
        .collect();
    let path = paths::socket_path();
    if let Some(dir) = path.parent() {
        std::fs::create_dir_all(dir)?;
    }
    std::fs::write(&path, json!({ "port": listener.local_addr()?.port(), "token": token }).to_string())?;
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
    writeln!(s, "{}", v["token"].as_str().unwrap_or(""))?;
    Ok(s)
}
