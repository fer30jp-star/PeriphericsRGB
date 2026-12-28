//! Hardware drivers. Each one knows its firmware's protocol and its limits; the
//! engine decides *what* to show, the driver decides *how*.

pub mod evision;
pub mod royuan;

use crate::color::Rgb;
use crate::model::{Effect, KeyGroup};
use crate::paths;
use std::collections::HashMap;
use std::io;

/// What key groups can do on a board.
#[derive(Clone, Copy, Debug, PartialEq, Eq, serde::Serialize)]
#[serde(rename_all = "lowercase")]
pub enum Groups {
    /// Each group has its own effect.
    Full,
    /// Color sectors: one plain color each, over a plain-color keyboard.
    Static,
}

pub trait Driver: Send {
    /// Stable id, e.g. "evision_320f_5000".
    fn id(&self) -> String {
        let (v, p) = self.vid_pid();
        format!("{}_{v:04x}_{p:04x}", self.profile_key())
    }
    fn name(&self) -> &str;
    fn node(&self) -> &str;
    fn vid_pid(&self) -> (u16, u16);
    /// Key of this keyboard inside a profile file ("royuan", "evision").
    fn profile_key(&self) -> &'static str;
    /// Firmware's default key -> LED index map.
    fn led_map(&self) -> &HashMap<String, u16>;
    fn led_count(&self) -> usize;
    fn per_key_note(&self) -> &'static str;
    /// Upper bound for live per-key frames; 0 = never stream.
    fn max_stream_fps(&mut self) -> u32;
    /// Per-key colors only live while refreshed (RAM): groups are always streamed.
    fn always_streams(&mut self) -> bool {
        false
    }
    /// `Static` for boards where a group would freeze every effect.
    fn groups(&self) -> Groups {
        Groups::Full
    }
    /// Whole-keyboard effects worth offering: leave out names that look the same here.
    fn effects(&self) -> &'static [Effect] {
        &Effect::ALL
    }
    /// Lighting LEDs one by one is harmless (no flash writes).
    fn led_probe_safe(&self) -> bool {
        true
    }
    /// Show the base group with the firmware's own effect.
    fn apply_native(&mut self, base: &KeyGroup) -> io::Result<()>;
    /// Show one per-key frame (dense, indexed by LED).
    fn send_leds(&mut self, leds: &[Rgb]) -> io::Result<()>;
    /// Save one per-key frame in the keyboard itself (survives without the program).
    fn store_leds(&mut self, leds: &[Rgb]) -> io::Result<()> {
        self.send_leds(leds)
    }
    /// Leave live per-key mode, if any.
    fn end_direct(&mut self) -> io::Result<()> {
        Ok(())
    }
    /// The app is closing with groups active: keep them visible if possible.
    fn store_on_exit(&mut self, _leds: &[Rgb]) -> io::Result<()> {
        Ok(())
    }
}

#[inline]
pub fn ck_ff(bytes: &[u8]) -> u8 {
    0xFFu8.wrapping_sub(bytes.iter().fold(0u8, |a, b| a.wrapping_add(*b)))
}

// ---- small per-model state that must survive restarts ----
fn quirks_path(vid: u16, pid: u16) -> std::path::PathBuf {
    paths::quirks_dir().join(format!("{vid:04x}_{pid:04x}.json"))
}

pub fn load_quirks(vid: u16, pid: u16) -> serde_json::Map<String, serde_json::Value> {
    std::fs::read_to_string(quirks_path(vid, pid))
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default()
}

pub fn save_quirks(vid: u16, pid: u16, q: &serde_json::Map<String, serde_json::Value>) {
    let _ = std::fs::create_dir_all(paths::quirks_dir());
    let _ = std::fs::write(quirks_path(vid, pid), serde_json::to_string_pretty(q).unwrap_or_default());
}

// ---- user LED calibration, per device and layout module ----
fn ledmap_path(vid: u16, pid: u16, layout: &str) -> std::path::PathBuf {
    paths::ledmaps_dir().join(format!("{vid:04x}_{pid:04x}_{layout}.json"))
}

pub fn load_calibration(vid: u16, pid: u16, layout: &str) -> HashMap<String, u16> {
    let v: serde_json::Value = std::fs::read_to_string(ledmap_path(vid, pid, layout))
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_default();
    v["keys"]
        .as_object()
        .map(|o| o.iter().filter_map(|(k, v)| Some((k.clone(), v.as_u64()? as u16))).collect())
        .unwrap_or_default()
}

pub fn save_calibration(vid: u16, pid: u16, layout: &str, map: &HashMap<String, u16>) -> io::Result<std::path::PathBuf> {
    std::fs::create_dir_all(paths::ledmaps_dir())?;
    let path = ledmap_path(vid, pid, layout);
    let body = serde_json::json!({
        "vendor_id": format!("{vid:#06x}"), "product_id": format!("{pid:#06x}"),
        "layout": layout, "keys": map,
    });
    std::fs::write(&path, serde_json::to_string_pretty(&body)?)?;
    Ok(path)
}

pub fn delete_calibration(vid: u16, pid: u16, layout: &str) -> io::Result<()> {
    match std::fs::remove_file(ledmap_path(vid, pid, layout)) {
        Err(e) if e.kind() != io::ErrorKind::NotFound => Err(e),
        _ => Ok(()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The published calibrations are the ones the program really uses.
    #[test]
    fn published_calibrations_match_the_built_in_maps() {
        let keys = |json: &str| -> HashMap<String, u16> {
            serde_json::from_value(serde_json::from_str::<serde_json::Value>(json).unwrap()["keys"].clone()).unwrap()
        };
        assert_eq!(&keys(include_str!("../../calibraciones/3151_4010_full_104.json")), royuan::led_map());
        assert_eq!(keys(include_str!("../../calibraciones/320f_5000_redragon_k585.json")), crate::layout::get("redragon_k585").leds);
    }
}
