//! Windows: closes the service in order when the session ends. A program without windows
//! gets no notice, and a keyboard lit from the PC would lose its still version.

use crate::ipc::STOP;
use std::ptr::{null, null_mut};
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};
use windows_sys::Win32::Foundation::{HWND, LPARAM, LRESULT, WPARAM};
use windows_sys::Win32::System::LibraryLoader::GetModuleHandleW;
use windows_sys::Win32::UI::WindowsAndMessaging::*;

/// The keyboards are in their final state: Windows may end the process.
pub static FINISHED: AtomicBool = AtomicBool::new(false);
/// Windows ends programs that take 5 seconds.
const PATIENCE: Duration = Duration::from_millis(4500);

unsafe extern "system" fn on_message(win: HWND, msg: u32, w: WPARAM, l: LPARAM) -> LRESULT {
    match msg {
        WM_CLOSE => STOP.store(true, Ordering::SeqCst),
        WM_ENDSESSION if w != 0 => {
            STOP.store(true, Ordering::SeqCst);
            let limit = Instant::now() + PATIENCE;
            while !FINISHED.load(Ordering::SeqCst) && Instant::now() < limit {
                std::thread::sleep(Duration::from_millis(20));
            }
        }
        _ => return DefWindowProcW(win, msg, w, l),
    }
    0
}

/// Sets `STOP` when the session ends or something asks the service to close. The window
/// is never shown, but it cannot be a message-only one: those get no such notices.
pub fn watch() {
    std::thread::spawn(|| unsafe {
        let class: Vec<u16> = "STATIC\0".encode_utf16().collect();
        let win = CreateWindowExW(WS_EX_TOOLWINDOW, class.as_ptr(), null(), WS_POPUP, 0, 0, 0, 0, null_mut(), null_mut(), GetModuleHandleW(null()), null());
        if win.is_null() {
            return;
        }
        SetWindowLongPtrW(win, GWLP_WNDPROC, on_message as *const () as isize);
        let mut msg: MSG = std::mem::zeroed();
        while GetMessageW(&mut msg, null_mut(), 0, 0) > 0 {
            DispatchMessageW(&msg);
        }
    });
}
