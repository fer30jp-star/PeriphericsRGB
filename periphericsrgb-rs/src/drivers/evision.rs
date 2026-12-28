//! EVision / Sonix keyboards (VID 0x320F), e.g. Redragon K585 DITI.
//!
//! 64-byte output reports, ID 4, on usage page 0xFF1C:
//!   [0] 0x04 [1..2] LE sum of bytes 3..63 [3] cmd [4] size [5..6] offset [7] status [8..] data
//! The controller echoes every packet; the next one waits for that echo.
//!
//! * Parameters: [mode, brightness 0..4, speed 0 fast..5 slow, dir, random, R, G, B]
//!   at offset 0 (V1), or in profile N at N*0x40+1 on boards answering AA 55 (V2).
//! * Live per-key colors in RAM: 0x12 / 0x13, on boards that answer the capability
//!   query (AA 55, or 55 AA like the K585). Safe to stream; fades without refresh.
//! * Otherwise mode 0x14 + 0x11 color table, saved by the firmware itself.

use super::Driver;
use crate::color::Rgb;
use crate::detect::Node;
use crate::hid::Hid;
use crate::model::{ColorMode, Effect, KeyGroup};
use std::collections::HashMap;
use std::io;
use std::sync::OnceLock;
use std::time::Duration;

pub const REPORT_ID: u8 = 0x04;
pub const CMD_BEGIN: u8 = 0x01;
pub const CMD_END: u8 = 0x02;
pub const CMD_CAPS: u8 = 0x03;
pub const CMD_READ: u8 = 0x05;
pub const CMD_WRITE: u8 = 0x06;
pub const CMD_CUSTOM_COLORS: u8 = 0x11;
pub const CMD_DIRECT: u8 = 0x12;
pub const CMD_DIRECT_END: u8 = 0x13;
pub const MODE_CUSTOM: u8 = 0x14;
pub const LED_COUNT: usize = 126;
const CHUNK_V1: usize = 0x36;
const CHUNK_V2: usize = 56;

/// Firmware mode for each effect (OEM list / OpenRGB).
pub fn mode_for(e: Effect) -> u8 {
    match e {
        Effect::ColorWave => 0x01,
        Effect::Clouds => 0x02,
        Effect::WindingPaths => 0x03,
        Effect::SpectrumCycle | Effect::TrialLight => 0x04,
        Effect::Breathing => 0x05,
        Effect::ReactiveRipple => 0x08,
        Effect::ReactiveKey => 0x07,
        Effect::ReactiveLine => 0x09,
        Effect::Starlight => 0x0A,
        Effect::Flowers => 0x0B,
        Effect::Meteor => 0x0C,
        Effect::Hurricane => 0x0D,
        Effect::Accumulate => 0x0E,
        Effect::DigitalRain => 0x0F,
        Effect::BothWays | Effect::Visor | Effect::SineWave => 0x10,
        Effect::Surmount => 0x11,
        Effect::FastFurious | Effect::RainbowCircle => 0x12,
        Effect::CustomMatrix | Effect::Sectors => MODE_CUSTOM,
        Effect::Static | Effect::Off | Effect::SoundReactive => 0x06,
    }
}

/// OpenRGB's matrix for 320F:5000 full-size boards (row * 21 + column).
pub fn led_map() -> &'static HashMap<String, u16> {
    static MAP: OnceLock<HashMap<String, u16>> = OnceLock::new();
    MAP.get_or_init(|| {
        let rows: [(u16, &[&str]); 6] = [
            (0, &["ESC", "F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12", "", "PRTSC", "SCRLK", "PAUSE"]),
            (21, &["GRAVE", "1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "MINUS", "EQUAL", "BACKSPACE", "INS", "HOME", "PGUP", "NUM_LOCK", "NUM_SLASH", "NUM_STAR", "NUM_MINUS"]),
            (42, &["TAB", "Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P", "LBRACKET", "RBRACKET", "BACKSLASH", "DEL", "END", "PGDN", "NUM_7", "NUM_8", "NUM_9", "NUM_PLUS"]),
            (63, &["CAPS", "A", "S", "D", "F", "G", "H", "J", "K", "L", "SEMICOLON", "QUOTE", "", "ENTER", "", "", "", "NUM_4", "NUM_5", "NUM_6"]),
            (84, &["LSHIFT", "", "Z", "X", "C", "V", "B", "N", "M", "COMMA", "DOT", "SLASH", "", "RSHIFT", "", "UP", "", "NUM_1", "NUM_2", "NUM_3", "NUM_ENTER"]),
            (105, &["LCTRL", "LWIN", "LALT", "SPACE", "RALT", "RWIN", "MENU", "", "RCTRL", "", "", "", "", "", "LEFT", "DOWN", "RIGHT", "", "NUM_0", "NUM_DOT"]),
        ];
        let mut m = HashMap::new();
        for (first, keys) in rows {
            for (i, k) in keys.iter().enumerate() {
                if !k.is_empty() {
                    m.insert(format!("KEY_{k}"), first + i as u16);
                }
            }
        }
        m
    })
}

pub struct Evision {
    node: Node,
    hid: Option<Hid>,
    probed: bool,
    v2_params: bool,
    direct_slots: usize,
    direct_active: bool,
    custom_active: bool,
}

pub fn checksum(buf: &mut [u8; 64]) {
    let s: u16 = buf[3..].iter().fold(0u16, |a, b| a.wrapping_add(*b as u16));
    buf[1] = s as u8;
    buf[2] = (s >> 8) as u8;
}

pub fn packet(cmd: u8, offset: u16, data: &[u8], size: Option<u8>) -> [u8; 64] {
    let mut buf = [0u8; 64];
    buf[0] = REPORT_ID;
    buf[3] = cmd;
    buf[4] = size.unwrap_or(data.len() as u8);
    buf[5] = offset as u8;
    buf[6] = (offset >> 8) as u8;
    buf[8..8 + data.len()].copy_from_slice(data);
    checksum(&mut buf);
    buf
}

pub fn mode_packet(params: [u8; 8]) -> [u8; 64] {
    packet(CMD_WRITE, 0, &params, None)
}

/// V1 per-key table: 126 LEDs * RGB in 54-byte chunks.
pub fn custom_color_packets(leds: &[Rgb]) -> Vec<[u8; 64]> {
    let data = rgb_bytes(leds, LED_COUNT);
    data.chunks(CHUNK_V1).enumerate().map(|(i, c)| packet(CMD_CUSTOM_COLORS, (i * CHUNK_V1) as u16, c, None)).collect()
}

/// (first LED, count) of each direct packet on "55 AA" boards (K585). Their firmware
/// forces green on the first LED of any packet with more than one LED (seen on
/// camera), so packets start on unused slots and LEDs 0..5 travel alone.
const DIRECT_RUNS_K585: [(usize, usize); 11] =
    [(0, 1), (1, 1), (2, 1), (3, 1), (4, 1), (5, 1), (6, 18), (22, 18), (38, 18), (59, 18), (81, 5)];
/// The K585 reports 50 LEDs, but Fn, N, P and B live beyond that.
const K585_SLOTS: usize = 86;

pub fn direct_packets(leds: &[Rgb], slots: usize) -> Vec<[u8; 64]> {
    let data = rgb_bytes(leds, slots);
    if slots == K585_SLOTS {
        return DIRECT_RUNS_K585
            .iter()
            .map(|(first, n)| packet(CMD_DIRECT, (first * 3) as u16, &data[first * 3..(first + n) * 3], None))
            .collect();
    }
    data.chunks(CHUNK_V2).enumerate().map(|(i, c)| packet(CMD_DIRECT, (i * CHUNK_V2) as u16, c, None)).collect()
}

fn rgb_bytes(leds: &[Rgb], count: usize) -> Vec<u8> {
    let mut data = vec![0u8; count * 3];
    for (i, c) in leds.iter().take(count).enumerate() {
        data[i * 3..i * 3 + 3].copy_from_slice(&[c.r, c.g, c.b]);
    }
    data
}

/// [mode, brightness, speed, direction, random, R, G, B] for the base group.
pub fn native_params(base: &KeyGroup) -> [u8; 8] {
    let mut mode = mode_for(base.effect);
    if base.effect == Effect::Off {
        return [mode, 0, 3, 0, 0, 0, 0, 0];
    }
    let brightness = (base.brightness as f32 / 25.0).ceil().clamp(0.0, 4.0) as u8;
    let mut speed = ((100.0 - base.speed.min(100) as f32) / 20.0).round() as u8; // 0 fastest
    if base.effect == Effect::DigitalRain {
        speed = 0;
    }
    let mut random = 0;
    if base.effect != Effect::SoundReactive {
        match base.color_mode {
            ColorMode::Multicolor | ColorMode::Random => random = 1,
            ColorMode::Cycle if base.effect == Effect::Static => mode = mode_for(Effect::SpectrumCycle),
            ColorMode::Cycle => random = 1,
            _ => {}
        }
    }
    let c = base.color;
    [mode, brightness, speed.min(5), 0, random, c.r, c.g, c.b]
}

impl Evision {
    pub fn new(node: &Node) -> Self {
        Evision {
            node: node.clone(),
            hid: None,
            probed: false,
            v2_params: false,
            direct_slots: 0,
            direct_active: false,
            custom_active: false,
        }
    }

    fn dev(&mut self) -> io::Result<&mut Hid> {
        if self.hid.is_none() {
            self.hid = Some(Hid::open(&self.node.path)?);
        }
        Ok(self.hid.as_mut().unwrap())
    }

    /// Writes one packet and waits for its echo (other input reports are skipped:
    /// this node also carries the keyboard's own key reports).
    fn transact(&mut self, pkt: &[u8; 64], timeout: Duration) -> io::Result<Option<Vec<u8>>> {
        let (cmd, lo, hi) = (pkt[3], pkt[5], pkt[6]);
        let dev = self.dev()?;
        while dev.read_input(Duration::ZERO)?.is_some() {}
        let res = (|| {
            dev.write_output(pkt)?;
            let deadline = std::time::Instant::now() + timeout;
            loop {
                let left = deadline.saturating_duration_since(std::time::Instant::now());
                if left.is_zero() {
                    return Ok(None);
                }
                match dev.read_input(left)? {
                    None => return Ok(None),
                    Some(r) if r.len() >= 8 && r[0] == REPORT_ID && r[3] == cmd && r[5] == lo && r[6] == hi => return Ok(Some(r)),
                    Some(_) => continue,
                }
            }
        })();
        if res.is_err() {
            self.hid = None; // reopen next time (device may have re-enumerated)
        }
        res
    }

    fn send(&mut self, packets: &[[u8; 64]]) -> io::Result<()> {
        for p in packets {
            self.transact(p, Duration::from_millis(100))?;
        }
        Ok(())
    }

    /// (status, payload) of one request.
    pub fn query(&mut self, cmd: u8, offset: u16, data: &[u8], size: Option<u8>) -> io::Result<Option<(u8, Vec<u8>)>> {
        Ok(self.transact(&packet(cmd, offset, data, size), Duration::from_millis(250))?.map(|r| {
            let n = (r[4] as usize).min(r.len() - 8);
            (r[7], r[8..8 + n].to_vec())
        }))
    }

    pub fn read_config(&mut self, offset: u16, len: usize) -> io::Result<Vec<u8>> {
        let mut out = Vec::new();
        while out.len() < len {
            let n = (len - out.len()).min(CHUNK_V2) as u8;
            match self.query(CMD_READ, offset + out.len() as u16, &[], Some(n))? {
                Some((0, d)) if !d.is_empty() => out.extend(d),
                _ => break,
            }
        }
        Ok(out)
    }

    fn probe(&mut self) {
        if self.probed || !crate::hid::node_exists(&self.node.path) {
            return;
        }
        self.probed = true;
        if let Ok(Some((0, caps))) = self.query(CMD_CAPS, 0, &[], Some(7)) {
            if caps.len() >= 6 && (caps[..2] == [0xAA, 0x55] || caps[..2] == [0x55, 0xAA]) {
                self.direct_slots = if caps[5] == 0 { LED_COUNT } else { caps[5] as usize };
                self.v2_params = caps[..2] == [0xAA, 0x55];
                if !self.v2_params && self.direct_slots == 50 {
                    self.direct_slots = K585_SLOTS;
                }
            }
        }
    }

    pub fn has_direct(&mut self) -> bool {
        self.probe();
        self.direct_slots > 0
    }

    fn store_custom(&mut self, leds: &[Rgb]) -> io::Result<()> {
        let mut pkts = Vec::new();
        if !self.custom_active {
            pkts.push(mode_packet([MODE_CUSTOM, 4, 3, 0, 0, 0, 0, 0]));
        }
        pkts.extend(custom_color_packets(leds));
        let r = self.send(&pkts);
        self.custom_active = r.is_ok();
        r
    }

    fn native_v2(&mut self, p: [u8; 8]) -> io::Result<()> {
        self.query(CMD_BEGIN, 0, &[], None)?;
        let profile = match self.query(CMD_READ, 0, &[], Some(1))? {
            Some((0, d)) if !d.is_empty() => d[0],
            _ => return Err(io::Error::other("no se pudo leer el perfil activo")),
        };
        let profile = if profile > 2 {
            self.query(CMD_WRITE, 0, &[0], None)?; // repair what older versions wrote there
            0
        } else {
            profile
        };
        let mut block = [0u8; 18];
        block[..8].copy_from_slice(&p);
        block[4] = if p[4] != 0 { 255 } else { 0 };
        self.query(CMD_WRITE, profile as u16 * 0x40 + 1, &block, None)?;
        self.query(CMD_END, 0, &[], None)?;
        Ok(())
    }
}

impl Driver for Evision {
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
        "evision"
    }
    fn led_map(&self) -> &HashMap<String, u16> {
        led_map()
    }
    fn led_count(&self) -> usize {
        LED_COUNT
    }
    fn per_key_note(&self) -> &'static str {
        "Color por tecla con el firmware del teclado."
    }
    fn max_stream_fps(&mut self) -> u32 {
        if self.has_direct() { 25 } else { 8 }
    }
    fn always_streams(&mut self) -> bool {
        self.has_direct()
    }
    fn apply_native(&mut self, base: &KeyGroup) -> io::Result<()> {
        self.end_direct()?;
        self.custom_active = false;
        let p = native_params(base);
        self.probe();
        if self.v2_params {
            self.native_v2(p)
        } else {
            self.send(&[mode_packet(p)])
        }
    }
    fn send_leds(&mut self, leds: &[Rgb]) -> io::Result<()> {
        if self.has_direct() {
            let slots = self.direct_slots;
            let r = self.send(&direct_packets(leds, slots));
            self.direct_active = r.is_ok();
            return r;
        }
        self.store_custom(leds)
    }
    fn store_leds(&mut self, leds: &[Rgb]) -> io::Result<()> {
        self.end_direct()?;
        self.store_custom(leds)
    }
    fn end_direct(&mut self) -> io::Result<()> {
        if self.direct_active {
            self.direct_active = false;
            self.query(CMD_DIRECT_END, 0, &[], None)?;
        }
        Ok(())
    }
    fn store_on_exit(&mut self, leds: &[Rgb]) -> io::Result<()> {
        if self.has_direct() {
            self.end_direct()?;
            self.store_custom(leds)?;
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn packet_layout_and_checksum() {
        let p = mode_packet([6, 4, 3, 0, 0, 255, 0, 0]);
        assert_eq!((p[0], p[3], p[4], p[8], p[13]), (4, CMD_WRITE, 8, 6, 255));
        let s: u16 = p[3..].iter().map(|b| *b as u16).sum();
        assert_eq!(p[1] as u16 | (p[2] as u16) << 8, s);
    }

    #[test]
    fn led_map_matches_openrgb() {
        let m = led_map();
        assert_eq!((m["KEY_W"], m["KEY_A"], m["KEY_SPACE"], m["KEY_RCTRL"], m["KEY_NUM_DOT"]), (44, 64, 108, 113, 124));
    }

    #[test]
    fn params_use_real_ranges() {
        let mut g = KeyGroup::base();
        for (slider, wire) in [(100, 0), (60, 2), (0, 5)] {
            g.speed = slider;
            assert_eq!(native_params(&g)[2], wire);
        }
        g.effect = Effect::Breathing;
        g.color = Rgb::new(0, 0, 255);
        assert_eq!(native_params(&g), [5, 4, 5, 0, 0, 0, 0, 255]);
        g.effect = Effect::Static;
        g.color_mode = ColorMode::Cycle;
        assert_eq!(native_params(&g)[0], 4);
    }

    #[test]
    fn per_key_packets() {
        let mut leds = vec![Rgb::BLACK; 50];
        leds[10] = Rgb::new(0, 255, 0);
        let d = direct_packets(&leds, 50);
        assert_eq!(d.len(), 3);
        assert_eq!(d[0][3], CMD_DIRECT);
        assert_eq!(&d[0][8 + 30..8 + 33], &[0, 255, 0]);
        leds.resize(K585_SLOTS, Rgb::BLACK);
        let k = direct_packets(&leds, K585_SLOTS);
        assert_eq!((k.len(), k[6][5], k[6][4]), (11, 18, 54));
        assert_eq!(&k[6][8 + 12..8 + 15], &[0, 255, 0]); // LED 10 inside the run from 6
        let c = custom_color_packets(&leds);
        assert_eq!(c.len(), 7);
        assert_eq!((c[1][3], c[1][4], c[1][5]), (CMD_CUSTOM_COLORS, 54, 54));
    }
}
