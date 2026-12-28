//! Windows: Raw Input, the only way to tell which keyboard a key came from (the
//! system keeps keyboards' HID interfaces for itself).

use super::{key_id, scancode_usage, Event, Presses, CANCEL};
use std::collections::HashMap;
use std::io;
use std::mem::{size_of, zeroed};
use std::ptr::{null, null_mut};
use std::sync::atomic::Ordering;
use std::sync::mpsc::{channel, Receiver, RecvTimeoutError, Sender};
use std::time::{Duration, Instant};
use windows_sys::core::BOOL;
use windows_sys::Win32::Foundation::HANDLE;
use windows_sys::Win32::System::Console::*;
use windows_sys::Win32::System::LibraryLoader::GetModuleHandleW;
use windows_sys::Win32::UI::Input::*;
use windows_sys::Win32::UI::WindowsAndMessaging::*;

unsafe extern "system" fn on_ctrl(kind: u32) -> BOOL {
    if kind == CTRL_C_EVENT {
        CANCEL.store(true, Ordering::SeqCst);
        1
    } else {
        0
    }
}

/// While it lives, keys typed in the console are neither shown nor kept, and Ctrl+C
/// sets `cancelled()` instead of killing the program.
pub struct QuietTerminal(u32);

impl QuietTerminal {
    pub fn new() -> Self {
        CANCEL.store(false, Ordering::SeqCst);
        unsafe {
            SetConsoleCtrlHandler(Some(on_ctrl), 1);
            let h = GetStdHandle(STD_INPUT_HANDLE);
            let mut mode = 0;
            GetConsoleMode(h, &mut mode);
            SetConsoleMode(h, mode & !(ENABLE_ECHO_INPUT | ENABLE_LINE_INPUT | ENABLE_QUICK_EDIT_MODE) | ENABLE_EXTENDED_FLAGS);
            QuietTerminal(mode)
        }
    }
}

impl Default for QuietTerminal {
    fn default() -> Self {
        Self::new()
    }
}

impl Drop for QuietTerminal {
    fn drop(&mut self) {
        unsafe {
            let h = GetStdHandle(STD_INPUT_HANDLE);
            FlushConsoleInputBuffer(h);
            SetConsoleMode(h, self.0);
            SetConsoleCtrlHandler(Some(on_ctrl), 0);
        }
    }
}

const PRINT_SCREEN: u8 = 0x46;

pub struct Watcher {
    rx: Receiver<(u8, bool)>,
    held: [bool; 256],
}

impl Watcher {
    pub fn open(vid: u16, pid: u16) -> io::Result<Watcher> {
        let (tx, rx) = channel();
        let (ready_tx, ready_rx) = channel();
        std::thread::spawn(move || unsafe { listen(vid, pid, tx, ready_tx) });
        ready_rx.recv().unwrap_or_else(|_| Err(io::Error::other("no se pudo leer el teclado")))?;
        Ok(Watcher { rx, held: [false; 256] })
    }
}

unsafe fn device_matches(dev: HANDLE, want: &str) -> bool {
    let mut name = [0u16; 512];
    let mut n = name.len() as u32;
    let got = GetRawInputDeviceInfoW(dev, RIDI_DEVICENAME, name.as_mut_ptr().cast(), &mut n);
    if got == u32::MAX || got as usize > name.len() {
        return false;
    }
    String::from_utf16_lossy(&name[..got as usize]).to_uppercase().contains(want)
}

/// Runs in its own thread, with a hidden window to receive the events.
unsafe fn listen(vid: u16, pid: u16, tx: Sender<(u8, bool)>, ready: Sender<io::Result<()>>) {
    let class: Vec<u16> = "STATIC\0".encode_utf16().collect();
    let win = CreateWindowExW(0, class.as_ptr(), null(), 0, 0, 0, 0, 0, HWND_MESSAGE, null_mut(), GetModuleHandleW(null()), null());
    let rid = RAWINPUTDEVICE { usUsagePage: 1, usUsage: 6, dwFlags: RIDEV_INPUTSINK, hwndTarget: win };
    if win.is_null() || RegisterRawInputDevices(&rid, 1, size_of::<RAWINPUTDEVICE>() as u32) == 0 {
        let _ = ready.send(Err(io::Error::last_os_error()));
        return;
    }
    let _ = ready.send(Ok(()));
    let want = format!("VID_{vid:04X}&PID_{pid:04X}");
    let mut known: HashMap<usize, bool> = HashMap::new();
    // Lets the loop notice that the reader is gone.
    SetTimer(win, 1, 500, None);
    let mut msg: MSG = zeroed();
    while GetMessageW(&mut msg, null_mut(), 0, 0) > 0 {
        if msg.message == WM_INPUT {
            let mut raw: RAWINPUT = zeroed();
            let mut size = size_of::<RAWINPUT>() as u32;
            let n = GetRawInputData(msg.lParam as _, RID_INPUT, (&mut raw as *mut RAWINPUT).cast(), &mut size, size_of::<RAWINPUTHEADER>() as u32);
            if n != u32::MAX && n > 0 && raw.header.dwType == RIM_TYPEKEYBOARD {
                let dev = raw.header.hDevice;
                if *known.entry(dev as usize).or_insert_with(|| device_matches(dev, &want)) {
                    let k = raw.data.keyboard;
                    let flag = |f: u32| k.Flags as u32 & f != 0;
                    if let Some(u) = scancode_usage(k.MakeCode, flag(RI_KEY_E0), flag(RI_KEY_E1)) {
                        if tx.send((u, !flag(RI_KEY_BREAK))).is_err() {
                            break;
                        }
                    }
                }
            }
        } else if msg.message == WM_TIMER && tx.send((0, false)).is_err() {
            break;
        }
        DispatchMessageW(&msg);
    }
    DestroyWindow(win);
}

impl Presses for Watcher {
    fn wait(&mut self, timeout: Duration) -> Event {
        let deadline = Instant::now() + timeout;
        loop {
            if super::cancelled() {
                return Event::Abort;
            }
            let left = deadline.saturating_duration_since(Instant::now());
            match self.rx.recv_timeout(left.min(Duration::from_millis(200))) {
                Ok((u, down)) => {
                    let was = std::mem::replace(&mut self.held[u as usize], down);
                    // Windows keeps the press of Print Screen for its screenshots and only
                    // the release gets here. Not for other keys: Enter may still be held
                    // from starting the assistant.
                    let only_release = u == PRINT_SCREEN && !down && !was;
                    if (!down || was) && !only_release {
                        continue; // release or auto-repeat
                    }
                    if u == 0x06 && (self.held[0xE0] || self.held[0xE4]) {
                        return Event::Abort;
                    }
                    if let Some(k) = key_id(u) {
                        return Event::Key(k);
                    }
                }
                Err(RecvTimeoutError::Timeout) if left.is_zero() => return Event::Timeout,
                Err(RecvTimeoutError::Timeout) => {}
                Err(RecvTimeoutError::Disconnected) => return Event::Abort,
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn pressed(events: &[(u8, bool)]) -> Vec<String> {
        let (tx, rx) = channel();
        events.iter().for_each(|e| tx.send(*e).unwrap());
        let mut w = Watcher { rx, held: [false; 256] };
        std::iter::from_fn(|| match w.wait(Duration::from_millis(1)) {
            Event::Key(k) => Some(k),
            _ => None,
        })
        .collect()
    }

    /// As seen on Windows 11: only the release of Print Screen arrives.
    #[test]
    fn print_screen_counts_once() {
        assert_eq!(pressed(&[(0x46, false)]), ["KEY_PRTSC"]);
        assert_eq!(pressed(&[(0x46, true), (0x46, true), (0x46, false)]), ["KEY_PRTSC"]);
        assert_eq!(pressed(&[(0x46, false), (0x46, false)]), ["KEY_PRTSC", "KEY_PRTSC"]);
        // Enter still held when the assistant started, then a normal key.
        assert_eq!(pressed(&[(0x28, false), (0x04, true), (0x04, false)]), ["KEY_A"]);
    }
}
