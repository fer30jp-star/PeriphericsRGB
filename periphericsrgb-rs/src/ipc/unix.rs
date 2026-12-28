use crate::paths;
use std::io::{self, BufRead};
use std::os::unix::fs::PermissionsExt;
pub use std::os::unix::net::UnixListener as Listener;
pub use std::os::unix::net::UnixStream as Stream;

pub fn bind() -> io::Result<Listener> {
    let path = paths::socket_path();
    let _ = std::fs::remove_file(&path);
    let listener = Listener::bind(&path)?;
    std::fs::set_permissions(&path, std::fs::Permissions::from_mode(0o600))?;
    Ok(listener)
}

/// The socket's permissions already did it.
pub fn check_client(_: &mut impl BufRead) -> io::Result<()> {
    Ok(())
}

pub fn connect() -> io::Result<Stream> {
    Stream::connect(paths::socket_path())
}
