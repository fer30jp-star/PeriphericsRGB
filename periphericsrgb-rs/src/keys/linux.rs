//! Linux: the keyboard's own hidraw nodes (no root, no evdev).

use super::{key_id, Decoder, Event, Presses, CANCEL};
use crate::hid;
use std::collections::{BTreeSet, HashMap, VecDeque};
use std::fs::{File, OpenOptions};
use std::io::{self, Read};
use std::os::unix::fs::OpenOptionsExt;
use std::os::unix::io::AsRawFd;
use std::sync::atomic::Ordering;
use std::time::{Duration, Instant};

extern "C" fn on_sigint(_: libc::c_int) {
    CANCEL.store(true, Ordering::SeqCst);
}

/// While it lives, keys typed in the terminal are neither shown nor kept, and
/// Ctrl+C sets `cancelled()` instead of killing the program.
pub struct QuietTerminal(Option<libc::termios>);

impl QuietTerminal {
    pub fn new() -> Self {
        CANCEL.store(false, Ordering::SeqCst);
        unsafe {
            libc::signal(libc::SIGINT, on_sigint as *const () as libc::sighandler_t);
            let mut t: libc::termios = std::mem::zeroed();
            if libc::tcgetattr(0, &mut t) != 0 {
                return QuietTerminal(None);
            }
            let mut raw = t;
            raw.c_lflag &= !(libc::ECHO | libc::ICANON);
            libc::tcsetattr(0, libc::TCSANOW, &raw);
            QuietTerminal(Some(t))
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
            if let Some(t) = &self.0 {
                libc::tcsetattr(0, libc::TCSAFLUSH, t);
            }
            libc::signal(libc::SIGINT, libc::SIG_DFL);
        }
    }
}

struct Node {
    file: File,
    dec: Decoder,
    /// Usages held, per report ID.
    held: HashMap<u8, BTreeSet<u8>>,
}

pub struct Watcher {
    nodes: Vec<Node>,
    queue: VecDeque<u8>,
}

impl Watcher {
    pub fn open(vid: u16, pid: u16) -> io::Result<Watcher> {
        let mut nodes = Vec::new();
        let mut last = None;
        for n in hid::nodes().into_iter().filter(|n| (n.vid, n.pid) == (vid, pid)) {
            let name = n.path.trim_start_matches("/dev/");
            let dec = Decoder::new(&std::fs::read(format!("/sys/class/hidraw/{name}/device/report_descriptor")).unwrap_or_default());
            if !dec.has_keys() {
                continue;
            }
            match OpenOptions::new().read(true).custom_flags(libc::O_NONBLOCK).open(&n.path) {
                Ok(file) => nodes.push(Node { file, dec, held: HashMap::new() }),
                Err(e) => last = Some(e),
            }
        }
        if nodes.is_empty() {
            return Err(last.unwrap_or_else(|| io::Error::other("el teclado no expone sus teclas")));
        }
        Ok(Watcher { nodes, queue: VecDeque::new() })
    }

    fn is_held(&self, u: u8) -> bool {
        self.nodes.iter().any(|n| n.held.values().any(|s| s.contains(&u)))
    }

    fn pump(&mut self) {
        for n in &mut self.nodes {
            let mut buf = [0u8; 128];
            while let Ok(len) = n.file.read(&mut buf) {
                if len == 0 {
                    break;
                }
                if let Some((rid, down)) = n.dec.decode(&buf[..len]) {
                    let before = n.held.insert(rid, down.clone()).unwrap_or_default();
                    self.queue.extend(down.difference(&before));
                }
            }
        }
    }
}

impl Presses for Watcher {
    fn wait(&mut self, timeout: Duration) -> Event {
        let deadline = Instant::now() + timeout;
        loop {
            if super::cancelled() {
                return Event::Abort;
            }
            self.pump();
            while let Some(u) = self.queue.pop_front() {
                if u == 0x06 && (self.is_held(0xE0) || self.is_held(0xE4)) {
                    return Event::Abort;
                }
                if let Some(k) = key_id(u) {
                    return Event::Key(k);
                }
            }
            let left = deadline.saturating_duration_since(Instant::now());
            if left.is_zero() {
                return Event::Timeout;
            }
            let mut fds: Vec<libc::pollfd> = self.nodes.iter()
                .map(|n| libc::pollfd { fd: n.file.as_raw_fd(), events: libc::POLLIN, revents: 0 }).collect();
            unsafe { libc::poll(fds.as_mut_ptr(), fds.len() as libc::nfds_t, left.as_millis().clamp(1, 200) as i32) };
            if fds.iter().any(|f| f.revents & (libc::POLLERR | libc::POLLHUP) != 0) {
                return Event::Abort; // unplugged
            }
        }
    }
}
