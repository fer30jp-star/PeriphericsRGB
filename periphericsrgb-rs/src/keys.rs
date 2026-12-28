//! Key presses of ONE keyboard (hidraw on Linux, Raw Input on Windows).
//! Used only by the mapping assistant while it runs; nothing is stored.

use std::collections::{BTreeSet, HashMap};
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;

#[cfg(unix)]
mod linux;
#[cfg(unix)]
pub use linux::*;
#[cfg(windows)]
mod windows;
#[cfg(windows)]
pub use windows::*;

/// Ctrl+C typed in the terminal, on any keyboard.
static CANCEL: AtomicBool = AtomicBool::new(false);

pub fn cancelled() -> bool {
    CANCEL.load(Ordering::SeqCst)
}

/// One input field of the keyboard usage page (7).
#[derive(Clone, Debug)]
struct Field {
    report_id: u8,
    bit: usize,
    size: usize,
    count: usize,
    usage_min: u32,
    array: bool,
}

#[derive(Clone, Debug, Default)]
pub struct Decoder {
    fields: Vec<Field>,
    numbered: bool,
}

impl Decoder {
    pub fn new(d: &[u8]) -> Decoder {
        let (mut page, mut rid, mut size, mut count) = (0u32, 0u8, 0usize, 0usize);
        let mut usage_min = None;
        let mut bits: HashMap<u8, usize> = HashMap::new();
        let mut out = Decoder::default();
        let mut i = 0;
        while i < d.len() {
            let b0 = d[i];
            let n = match b0 & 3 { 3 => 4, x => x as usize };
            let val = d.iter().skip(i + 1).take(n).enumerate().fold(0u32, |a, (j, b)| a | (*b as u32) << (8 * j));
            i += 1 + n;
            match ((b0 >> 2) & 3, b0 >> 4) {
                (1, 0) => page = val,
                (1, 7) => size = val as usize,
                (1, 8) => {
                    rid = val as u8;
                    out.numbered = true;
                }
                (1, 9) => count = val as usize,
                (2, 0) | (2, 1) => usage_min = usage_min.or(Some(val)),
                (0, kind) => {
                    if kind == 8 {
                        let at = bits.entry(rid).or_default();
                        if page == 7 && val & 1 == 0 {
                            out.fields.push(Field {
                                report_id: rid, bit: *at, size, count,
                                usage_min: usage_min.unwrap_or(0), array: val & 2 == 0,
                            });
                        }
                        *at += size * count;
                    }
                    usage_min = None;
                }
                _ => {}
            }
        }
        out
    }

    pub fn has_keys(&self) -> bool {
        !self.fields.is_empty()
    }

    /// Usages held down, per report ID; None if this report carries no keys.
    pub fn decode(&self, report: &[u8]) -> Option<(u8, BTreeSet<u8>)> {
        let (rid, body) = if self.numbered { (*report.first()?, &report[1..]) } else { (0, report) };
        let mut down = BTreeSet::new();
        let mut any = false;
        for f in self.fields.iter().filter(|f| f.report_id == rid) {
            any = true;
            for n in 0..f.count {
                let at = f.bit + n * f.size;
                let v = (0..f.size.min(16)).fold(0u32, |a, b| {
                    let p = at + b;
                    a | ((body.get(p / 8).copied().unwrap_or(0) >> (p % 8) & 1) as u32) << b
                });
                let usage = if f.array { v } else if v != 0 { f.usage_min + n as u32 } else { 0 };
                if (4..=0xE7).contains(&usage) {
                    down.insert(usage as u8);
                }
            }
        }
        any.then_some((rid, down))
    }
}

/// HID keyboard usage -> key id.
pub fn key_id(u: u8) -> Option<String> {
    const A: [&str; 62] = [
        "ENTER", "ESC", "BACKSPACE", "TAB", "SPACE", "MINUS", "EQUAL", "LBRACKET", "RBRACKET", "BACKSLASH", "BACKSLASH",
        "SEMICOLON", "QUOTE", "GRAVE", "COMMA", "DOT", "SLASH", "CAPS", "F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8",
        "F9", "F10", "F11", "F12", "PRTSC", "SCRLK", "PAUSE", "INS", "HOME", "PGUP", "DEL", "END", "PGDN", "RIGHT",
        "LEFT", "DOWN", "UP", "NUM_LOCK", "NUM_SLASH", "NUM_STAR", "NUM_MINUS", "NUM_PLUS", "NUM_ENTER", "NUM_1",
        "NUM_2", "NUM_3", "NUM_4", "NUM_5", "NUM_6", "NUM_7", "NUM_8", "NUM_9", "NUM_0", "NUM_DOT", "102ND", "MENU",
    ];
    const M: [&str; 8] = ["LCTRL", "LSHIFT", "LALT", "LWIN", "RCTRL", "RSHIFT", "RALT", "RWIN"];
    let name = match u {
        0x04..=0x1D => ((b'A' + u - 4) as char).to_string(),
        0x1E..=0x26 => ((b'1' + u - 0x1E) as char).to_string(),
        0x27 => "0".into(),
        0x28..=0x65 => A[(u - 0x28) as usize].into(),
        0xE0..=0xE7 => M[(u - 0xE0) as usize].into(),
        _ => return None,
    };
    Some(format!("KEY_{name}"))
}

/// PC scan code (set 1, as Windows reports it) -> HID keyboard usage.
pub fn scancode_usage(code: u16, e0: bool, e1: bool) -> Option<u8> {
    // Codes 0x01..=0x53 without prefix.
    const PLAIN: [u8; 83] = [
        0x29, 0x1E, 0x1F, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x2D, 0x2E, 0x2A, 0x2B, // Esc 1..0 - = Bksp Tab
        0x14, 0x1A, 0x08, 0x15, 0x17, 0x1C, 0x18, 0x0C, 0x12, 0x13, 0x2F, 0x30, 0x28, 0xE0, // Q..P [ ] Enter LCtrl
        0x04, 0x16, 0x07, 0x09, 0x0A, 0x0B, 0x0D, 0x0E, 0x0F, 0x33, 0x34, 0x35, 0xE1, 0x31, // A..L ; ' ` LShift backslash
        0x1D, 0x1B, 0x06, 0x19, 0x05, 0x11, 0x10, 0x36, 0x37, 0x38, 0xE5, 0x55, 0xE2, 0x2C, 0x39, // Z..M , . / RShift * LAlt Space Caps
        0x3A, 0x3B, 0x3C, 0x3D, 0x3E, 0x3F, 0x40, 0x41, 0x42, 0x43, 0x53, 0x47, // F1..F10 NumLock ScrollLock
        0x5F, 0x60, 0x61, 0x56, 0x5C, 0x5D, 0x5E, 0x57, 0x59, 0x5A, 0x5B, 0x62, 0x63, // numeric pad
    ];
    if e1 {
        return (code == 0x1D).then_some(0x48); // Pause
    }
    if e0 {
        return Some(match code {
            0x1C => 0x58, 0x1D => 0xE4, 0x35 => 0x54, 0x37 => 0x46, 0x38 => 0xE6, 0x46 => 0x48,
            0x47 => 0x4A, 0x48 => 0x52, 0x49 => 0x4B, 0x4B => 0x50, 0x4D => 0x4F, 0x4F => 0x4D,
            0x50 => 0x51, 0x51 => 0x4E, 0x52 => 0x49, 0x53 => 0x4C, 0x5B => 0xE3, 0x5C => 0xE7,
            0x5D => 0x65,
            _ => return None, // media keys, fake shifts
        });
    }
    match code {
        0x54 => Some(0x46), // Alt+PrintScreen
        0x56 => Some(0x64),
        0x57 => Some(0x44),
        0x58 => Some(0x45),
        _ => PLAIN.get((code as usize).checked_sub(1)?).copied(),
    }
}

#[derive(Debug, PartialEq)]
pub enum Event {
    Key(String),
    Timeout,
    /// Ctrl+C or unplugged.
    Abort,
}

pub trait Presses {
    fn wait(&mut self, timeout: Duration) -> Event;
}

#[cfg(test)]
mod tests {
    use super::*;

    fn unhex(s: &str) -> Vec<u8> {
        (0..s.len() / 2).map(|i| u8::from_str_radix(&s[2 * i..2 * i + 2], 16).unwrap()).collect()
    }

    #[test]
    fn real_royuan_boot_report() {
        let d = Decoder::new(&unhex("05010906a1010508150025011901290575019505910295039101050719e029e775019508810295088101150026ff0019002aff00750895068100c0"));
        let (_, k) = d.decode(&[0x02, 0, 0x1A, 0, 0, 0, 0, 0]).unwrap(); // left shift + W
        assert_eq!(k.into_iter().filter_map(key_id).collect::<Vec<_>>(), ["KEY_W", "KEY_LSHIFT"]);
    }

    #[test]
    fn real_royuan_nkro_report() {
        let d = Decoder::new(&unhex("050c0901a101850319002a3c031500263c03950175108100c005010980a101850205011981298315002501950375018102950175058101c005010906a101850105071500250119002977957875018102c0"));
        assert!(d.decode(&[3, 1, 0]).is_none()); // media report
        let mut r = [0u8; 16];
        r[0] = 1;
        r[1 + 0x2C / 8] |= 1 << (0x2C % 8);
        let (_, k) = d.decode(&r).unwrap();
        assert_eq!(k.into_iter().filter_map(key_id).collect::<Vec<_>>(), ["KEY_SPACE"]);
    }

    #[test]
    fn real_evision_nkro_report() {
        // Bits start at usage 4; report 4 (lighting replies) must be ignored.
        let d = Decoder::new(&unhex("05010906a101850105071904297015002501750195788102c0061cff0992a101850419002aff00150026ff007508953f9100190029ff8100c0"));
        let mut r = [0u8; 16];
        r[0] = 1;
        r[1] = 0b1;
        assert_eq!(d.decode(&r).unwrap().1.into_iter().filter_map(key_id).collect::<Vec<_>>(), ["KEY_A"]);
        assert!(d.decode(&[4, 1, 2, 3]).is_none());
    }

    #[test]
    fn windows_scancodes() {
        let k = |c, e0, e1| scancode_usage(c, e0, e1).and_then(key_id).unwrap_or_default();
        for (c, e0, want) in [
            (0x01, false, "ESC"), (0x0B, false, "0"), (0x10, false, "Q"), (0x1C, false, "ENTER"), (0x1E, false, "A"),
            (0x26, false, "L"), (0x29, false, "GRAVE"), (0x2B, false, "BACKSLASH"), (0x2C, false, "Z"), (0x35, false, "SLASH"),
            (0x36, false, "RSHIFT"), (0x39, false, "SPACE"), (0x3A, false, "CAPS"), (0x3B, false, "F1"), (0x44, false, "F10"),
            (0x45, false, "NUM_LOCK"), (0x46, false, "SCRLK"), (0x47, false, "NUM_7"), (0x4A, false, "NUM_MINUS"),
            (0x52, false, "NUM_0"), (0x53, false, "NUM_DOT"), (0x56, false, "102ND"), (0x58, false, "F12"),
            (0x1C, true, "NUM_ENTER"), (0x48, true, "UP"), (0x4B, true, "LEFT"), (0x4D, true, "RIGHT"), (0x50, true, "DOWN"),
            (0x47, true, "HOME"), (0x53, true, "DEL"), (0x5B, true, "LWIN"), (0x5D, true, "MENU"), (0x38, true, "RALT"),
        ] {
            assert_eq!(k(c, e0, false), format!("KEY_{want}"));
        }
        assert_eq!(k(0x1D, false, true), "KEY_PAUSE");
        assert_eq!(k(0x2A, true, false), ""); // fake shift
        assert_eq!(scancode_usage(0, false, false), None);
    }

    #[test]
    fn usage_table() {
        for (u, k) in [(0x27, "KEY_0"), (0x53, "KEY_NUM_LOCK"), (0x62, "KEY_NUM_0"), (0x65, "KEY_MENU"), (0xE6, "KEY_RALT")] {
            assert_eq!(key_id(u).as_deref(), Some(k));
        }
        assert_eq!(key_id(0x66), None);
    }
}
