//! Starting and stopping periphericsrgbd from its clients (console and window).

use crate::ipc;
use serde_json::json;
use std::process::{Command, Stdio};
use std::time::Duration;

pub fn alive() -> bool {
    ipc::request(&json!({ "cmd": "profiles" })).is_ok()
}

fn wait(want: bool) -> bool {
    for _ in 0..80 {
        if alive() == want {
            return true;
        }
        std::thread::sleep(Duration::from_millis(100));
    }
    false
}

/// Runs the periphericsrgbd next to this program, without waiting for it.
pub fn spawn() -> bool {
    let exe = if cfg!(windows) { "periphericsrgbd.exe" } else { "periphericsrgbd" };
    let path = std::env::current_exe().ok().and_then(|p| Some(p.parent()?.join(exe))).unwrap_or_else(|| exe.into());
    let mut cmd = Command::new(path);
    cmd.stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        keep_own_handles();
        cmd.creation_flags(0x0000_0208); // DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    }
    cmd.spawn().is_ok()
}

/// A child gets every inheritable handle, not only its own three: with our output piped,
/// the service would keep that pipe open and whoever reads it would wait forever.
#[cfg(windows)]
fn keep_own_handles() {
    use windows_sys::Win32::Foundation::{SetHandleInformation, HANDLE_FLAG_INHERIT};
    use windows_sys::Win32::System::Console::{GetStdHandle, STD_ERROR_HANDLE, STD_INPUT_HANDLE, STD_OUTPUT_HANDLE};
    for h in [STD_INPUT_HANDLE, STD_OUTPUT_HANDLE, STD_ERROR_HANDLE] {
        unsafe { SetHandleInformation(GetStdHandle(h), HANDLE_FLAG_INHERIT, 0) };
    }
}

/// Through systemd where it is installed that way, else the program next to this one.
pub fn start() -> bool {
    if alive() {
        return true;
    }
    let systemd = cfg!(unix)
        && std::env::var_os("PERIPHERICSRGB_SOCKET").is_none()
        && Command::new("systemctl").args(["--user", "start", "periphericsrgbd"]).stderr(Stdio::null()).status().is_ok_and(|s| s.success());
    (systemd || spawn()) && wait(true)
}

pub fn stop() -> bool {
    !alive() || (ipc::request(&json!({ "cmd": "quit" })).is_ok() && wait(false))
}
