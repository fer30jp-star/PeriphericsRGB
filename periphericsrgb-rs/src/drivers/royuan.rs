//! ROYUAN keyboards (VID 0x3151; yc500 family), confirmed on a 3151:4010 board.
//!
//! 64-byte FEATURE reports, no report ID, on usage page 0xFFFF.
//!   SET_LEDPARAM 0x07 [07 mode speed bright flags R G B ck8]   speed wire 5 slow .. 1 fast
//!   GET_LEDPARAM 0x87 [87 0 0 0 0 0 0 ck7]
//!   SET_USERPIC  0x0C [0C 00 80 01 page 00 00 ck7] + 56 RGB bytes, 7 pages (384 bytes)
//! The picture is shown by mode 13 and lives in FLASH: uploads too close together
//! stall the endpoint until the keyboard is reconnected. Hence the cadence below,
//! and an identical picture is never written again (digest kept across restarts).
//! No live per-key colors: pages sent without the last one are accepted but never
//! shown (checked on camera, 2026-12-22), and nothing else tried here is per key.
//! 0x12 is the sleep timer on this family, not the animation command of others.

use super::{ck_ff, load_quirks, save_quirks, Driver, Groups};
use crate::color::Rgb;
use crate::detect::Node;
use crate::hid::{Hid, ReportInfo};
use crate::model::{ColorMode, Effect, KeyGroup};
use std::collections::HashMap;
use std::io;
use std::sync::OnceLock;
use std::thread::sleep;
use std::time::{Duration, Instant};

pub const CMD_SET_LEDPARAM: u8 = 0x07;
pub const CMD_GET_LEDPARAM: u8 = 0x87;
pub const CMD_SET_USERPIC: u8 = 0x0C;
pub const SLOTS: usize = 128;
pub const MODE_USER_PICTURE: u8 = 13;
const PAGE_DELAY: Duration = Duration::from_millis(100);
const SETTLE: Duration = Duration::from_secs(2);
const MIN_INTERVAL: Duration = Duration::from_secs(10);

/// One name per firmware mode. Recorded on camera without groups (2026-12-22): all of
/// these light and move except WindingPaths (a single faint snake, half the keyboard in
/// view) and ReactiveRipple/ReactiveKey (no key was pressed), which were not settled.
/// Left out because they repeat another mode: FastFurious (4), Hurricane (15),
/// Accumulate (9), TrialLight (7), Visor (10), SoundReactive (1).
const OWN_EFFECTS: [Effect; 18] = [
    Effect::Static, Effect::Breathing, Effect::ColorWave, Effect::SpectrumCycle, Effect::RainbowCircle,
    Effect::DigitalRain, Effect::Meteor, Effect::Clouds, Effect::Flowers, Effect::Starlight, Effect::SineWave,
    Effect::WindingPaths, Effect::Surmount, Effect::BothWays, Effect::ReactiveRipple, Effect::ReactiveLine,
    Effect::ReactiveKey, Effect::Off,
];

pub fn mode_for(e: Effect) -> u8 {
    match e {
        Effect::Off => 0,
        Effect::Static | Effect::SoundReactive => 1,
        Effect::Breathing => 2,
        Effect::SpectrumCycle => 3,
        Effect::ColorWave | Effect::FastFurious => 4,
        Effect::ReactiveRipple => 5,
        Effect::Starlight => 6,
        // 5, 8 and 14 stay dark until a key is pressed (checked on camera); 19 is always lit.
        Effect::WindingPaths | Effect::TrialLight => 7,
        Effect::Surmount | Effect::Accumulate => 9,
        // The firmware draws a sine wave here; "Visor" was a misleading name for it.
        Effect::SineWave | Effect::Visor => 10,
        Effect::BothWays => 11,
        Effect::Flowers => 12,
        Effect::CustomMatrix | Effect::Sectors => MODE_USER_PICTURE,
        Effect::ReactiveKey => 8,
        Effect::ReactiveLine => 14,
        Effect::RainbowCircle | Effect::Hurricane => 15,
        Effect::Clouds => 16,
        Effect::DigitalRain => 17,
        Effect::Meteor => 18,
    }
}

/// Column-major slots (slot = column * 6 + row). Read off a real full-size ISO 3151:4010
/// with a camera (color-coded pictures).
pub fn led_map() -> &'static HashMap<String, u16> {
    static MAP: OnceLock<HashMap<String, u16>> = OnceLock::new();
    MAP.get_or_init(|| {
        let cols: [[&str; 6]; 20] = [
            ["ESC", "GRAVE", "TAB", "CAPS", "LSHIFT", "LCTRL"],
            ["F1", "1", "Q", "A", "102ND", ""],
            ["F2", "2", "W", "S", "Z", "LWIN"],
            ["F3", "3", "E", "D", "X", "LALT"],
            ["F4", "4", "R", "F", "C", ""],
            ["F5", "5", "T", "G", "V", ""],
            ["F6", "6", "Y", "H", "B", "SPACE"],
            ["F7", "7", "U", "J", "N", ""],
            ["F8", "8", "I", "K", "M", ""],
            ["F9", "9", "O", "L", "COMMA", "RALT"],
            ["F10", "0", "P", "SEMICOLON", "DOT", "FN"],
            ["F11", "MINUS", "LBRACKET", "QUOTE", "SLASH", "MENU"],
            ["F12", "EQUAL", "RBRACKET", "BACKSLASH", "", "RCTRL"],
            ["PRTSC", "BACKSPACE", "", "ENTER", "RSHIFT", "LEFT"],
            ["SCRLK", "INS", "DEL", "PGUP", "UP", "DOWN"],
            ["PAUSE", "HOME", "END", "PGDN", "", "RIGHT"],
            ["", "NUM_LOCK", "NUM_7", "NUM_4", "NUM_1", ""],
            ["", "NUM_SLASH", "NUM_8", "NUM_5", "NUM_2", "NUM_0"],
            ["", "NUM_STAR", "NUM_9", "NUM_6", "NUM_3", "NUM_DOT"],
            ["", "NUM_MINUS", "NUM_PLUS", "", "NUM_ENTER", ""],
        ];
        let mut m = HashMap::new();
        for (c, col) in cols.iter().enumerate() {
            for (r, k) in col.iter().enumerate() {
                if !k.is_empty() {
                    m.insert(format!("KEY_{k}"), (c * 6 + r) as u16);
                }
            }
        }
        // This keyboard has Fn where the layout draws the right Win key.
        m.insert("KEY_RWIN".into(), m["KEY_FN"]);
        m
    })
}

pub fn ledparam_packet(mode: u8, speed_level: u8, brightness: u8, rainbow: bool, c: Rgb) -> [u8; 64] {
    let c = if c == Rgb::WHITE { Rgb::new(0xFA, 0xFA, 0xFA) } else { c };
    let mut p = [0u8; 64];
    p[..8].copy_from_slice(&[CMD_SET_LEDPARAM, mode, 5 - speed_level.min(4), brightness.min(4),
        if rainbow { 0x08 } else { 0x07 }, c.r, c.g, c.b]);
    p[8] = ck_ff(&p[..8]);
    p
}

pub fn userpic_packets(leds: &[Rgb]) -> Vec<[u8; 64]> {
    let mut data = [0u8; SLOTS * 3];
    for (i, c) in leds.iter().take(SLOTS).enumerate() {
        data[i * 3..i * 3 + 3].copy_from_slice(&[c.r, c.g, c.b]);
    }
    (0..7)
        .map(|page| {
            let mut p = [0u8; 64];
            p[..7].copy_from_slice(&[CMD_SET_USERPIC, 0, (SLOTS * 3) as u8, ((SLOTS * 3) >> 8) as u8, page as u8, 0, 0]);
            p[7] = ck_ff(&p[..7]);
            let chunk = &data[page * 56..((page + 1) * 56).min(data.len())];
            p[8..8 + chunk.len()].copy_from_slice(chunk);
            p
        })
        .collect()
}

/// (mode, speed level 0..4, brightness 0..4, rainbow) for the base group.
pub fn native_params(base: &KeyGroup) -> (u8, u8, u8, bool) {
    let mut mode = mode_for(base.effect);
    let mut speed = (base.speed.min(100) as f32 / 25.0).round() as u8;
    if matches!(base.effect, Effect::DigitalRain | Effect::FastFurious) {
        speed = 4;
    }
    let brightness = (base.brightness as f32 / 25.0).ceil().clamp(0.0, 4.0) as u8;
    let mut rainbow = false;
    if base.effect != Effect::SoundReactive {
        match base.color_mode {
            ColorMode::Multicolor | ColorMode::Random => {
                rainbow = true;
                if base.effect == Effect::Static {
                    mode = 4;
                }
            }
            ColorMode::Cycle => {
                rainbow = true;
                if base.effect == Effect::Static {
                    mode = 3;
                }
            }
            _ => {}
        }
    }
    (mode, speed, brightness, rainbow)
}

fn digest(leds: &[Rgb]) -> String {
    let mut h: u64 = 0xcbf29ce484222325;
    for c in leds.iter().take(SLOTS) {
        for b in [c.r, c.g, c.b] {
            h ^= b as u64;
            h = h.wrapping_mul(0x100000001b3);
        }
    }
    format!("{h:016x}")
}

pub struct Royuan {
    node: Node,
    ctl: ReportInfo,
    last_upload: Option<Instant>,
    busy_until: Option<Instant>,
    picture_mode: bool,
}

impl Royuan {
    pub fn new(node: &Node, ctl: ReportInfo) -> Self {
        Royuan { node: node.clone(), ctl, last_upload: None, busy_until: None, picture_mode: false }
    }

    fn feature(&mut self, payload: &[u8; 64]) -> io::Result<()> {
        Hid::open(&self.node.path)?.send_feature(self.ctl.report_id, payload, self.ctl.size)
    }

    fn wait_flash(&mut self) {
        if let Some(t) = self.busy_until.take() {
            sleep(t.saturating_duration_since(Instant::now()));
        }
    }

    pub fn query_ledparam(&mut self) -> io::Result<Option<Vec<u8>>> {
        let mut p = [0u8; 64];
        p[0] = CMD_GET_LEDPARAM;
        p[7] = ck_ff(&p[..7]);
        let mut dev = Hid::open(&self.node.path)?;
        dev.send_feature(self.ctl.report_id, &p, self.ctl.size)?;
        for _ in 0..5 {
            sleep(Duration::from_millis(50));
            let r = dev.get_feature(self.ctl.report_id, self.ctl.size)?;
            if r.first() == Some(&CMD_GET_LEDPARAM) {
                return Ok(Some(r));
            }
        }
        Ok(None)
    }

    fn select_picture(&mut self) -> io::Result<()> {
        self.feature(&ledparam_packet(MODE_USER_PICTURE, 2, 4, false, Rgb::new(0, 200, 200)))?;
        self.picture_mode = true;
        Ok(())
    }
}

impl Driver for Royuan {
    fn name(&self) -> &str {
        &self.node.name
    }
    fn node(&self) -> &str {
        &self.node.path
    }
    fn vid_pid(&self) -> (u16, u16) {
        (self.node.vid, self.node.pid)
    }
    fn profile_key(&self) -> &'static str {
        "royuan"
    }
    fn led_map(&self) -> &HashMap<String, u16> {
        led_map()
    }
    fn led_count(&self) -> usize {
        SLOTS
    }
    fn per_key_note(&self) -> &'static str {
        "Efectos del propio teclado. Los sectores de color funcionan con el efecto Estático."
    }
    /// Per-key colors are one stored still picture here, so any group stops all motion.
    fn groups(&self) -> Groups {
        Groups::Static
    }
    fn effects(&self) -> &'static [Effect] {
        &OWN_EFFECTS
    }
    fn max_stream_fps(&mut self) -> u32 {
        0
    }
    fn led_probe_safe(&self) -> bool {
        false
    }
    fn apply_native(&mut self, base: &KeyGroup) -> io::Result<()> {
        self.wait_flash();
        self.picture_mode = false;
        let (mode, speed, bright, rainbow) = native_params(base);
        self.feature(&ledparam_packet(mode, speed, bright, rainbow, base.color))
    }
    fn send_leds(&mut self, leds: &[Rgb]) -> io::Result<()> {
        let (vid, pid) = self.vid_pid();
        let mut q = load_quirks(vid, pid);
        let d = digest(leds);
        if q.get("userpic_digest").and_then(|v| v.as_str()) != Some(d.as_str()) {
            if let Some(t) = self.last_upload {
                sleep((t + MIN_INTERVAL).saturating_duration_since(Instant::now()));
            }
            self.wait_flash();
            self.last_upload = Some(Instant::now());
            for p in userpic_packets(leds) {
                self.feature(&p)?;
                sleep(PAGE_DELAY);
            }
            self.busy_until = Some(Instant::now() + SETTLE);
            q.insert("userpic_digest".into(), d.into());
            save_quirks(vid, pid, &q);
        }
        self.wait_flash();
        // Never a redundant mode switch right after an upload: that stalls the endpoint.
        if self.picture_mode { Ok(()) } else { self.select_picture() }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn userpic_header_as_sent_to_real_board() {
        let mut leds = vec![Rgb::BLACK; SLOTS];
        leds[14] = Rgb::new(1, 2, 3);
        let p = userpic_packets(&leds);
        assert_eq!(p.len(), 7);
        assert_eq!(&p[0][..8], &[0x0c, 0, 0x80, 0x01, 0, 0, 0, 0x72]);
        assert_eq!(&p[6][..8], &[0x0c, 0, 0x80, 0x01, 6, 0, 0, 0x6c]);
        assert_eq!(&p[0][8 + 42..8 + 45], &[1, 2, 3]);
    }

    #[test]
    fn ledparam_and_speed() {
        let p = ledparam_packet(2, 4, 4, false, Rgb::new(255, 0, 0));
        assert_eq!(&p[..5], &[0x07, 2, 1, 4, 0x07]);
        assert_eq!(p[8], ck_ff(&p[..8]));
        let mut g = KeyGroup::base();
        g.effect = Effect::DigitalRain;
        assert_eq!(native_params(&g).0, 17);
        g.speed = 0;
        g.effect = Effect::Breathing;
        assert_eq!(ledparam_packet(2, native_params(&g).1, 4, false, Rgb::BLACK)[2], 5);
    }

    #[test]
    fn offered_effects_are_all_different() {
        let modes: std::collections::HashSet<u8> = OWN_EFFECTS.iter().map(|e| mode_for(*e)).collect();
        assert_eq!(modes.len(), OWN_EFFECTS.len());
    }

    #[test]
    fn map_is_column_major() {
        let m = led_map();
        assert_eq!((m["KEY_W"], m["KEY_A"], m["KEY_S"], m["KEY_D"], m["KEY_ESC"]), (14, 9, 15, 21, 0));
        assert_eq!((m["KEY_ENTER"], m["KEY_RCTRL"], m["KEY_LEFT"], m["KEY_UP"], m["KEY_NUM_7"]), (81, 77, 83, 88, 98));
    }
}
