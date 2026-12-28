//! Lighting state: the base group (whole keyboard) plus independent custom groups.
//! Serialized with the same field names and values as the Python profiles.

use crate::color::Rgb;
use serde::{Deserialize, Serialize};

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum Effect {
    #[serde(rename = "Static")]
    Static,
    #[serde(rename = "Breathing")]
    Breathing,
    #[serde(rename = "Color Wave")]
    ColorWave,
    #[serde(rename = "Spectrum Cycle")]
    SpectrumCycle,
    #[serde(rename = "Reactive Ripple")]
    ReactiveRipple,
    #[serde(rename = "Reactive Line")]
    ReactiveLine,
    #[serde(rename = "Reactive Key")]
    ReactiveKey,
    #[serde(rename = "Starlight")]
    Starlight,
    #[serde(rename = "Hurricane")]
    Hurricane,
    #[serde(rename = "Visor")]
    Visor,
    #[serde(rename = "Sine Wave")]
    SineWave,
    #[serde(rename = "Rainbow Circle")]
    RainbowCircle,
    #[serde(rename = "Digital Rain")]
    DigitalRain,
    #[serde(rename = "Clouds")]
    Clouds,
    #[serde(rename = "Meteor")]
    Meteor,
    #[serde(rename = "Flowers")]
    Flowers,
    #[serde(rename = "Accumulate")]
    Accumulate,
    #[serde(rename = "Surmount")]
    Surmount,
    #[serde(rename = "Both Ways")]
    BothWays,
    #[serde(rename = "Winding Paths")]
    WindingPaths,
    #[serde(rename = "Trial of Light")]
    TrialLight,
    #[serde(rename = "Fast & Furious")]
    FastFurious,
    #[serde(rename = "Sector Lighting")]
    Sectors,
    #[serde(rename = "Per-Key Custom")]
    CustomMatrix,
    #[serde(rename = "Off")]
    Off,
    #[serde(rename = "Sound Reactive")]
    SoundReactive,
}

impl Effect {
    pub const ALL: [Effect; 26] = [
        Effect::Static, Effect::Breathing, Effect::ColorWave, Effect::SpectrumCycle,
        Effect::ReactiveRipple, Effect::ReactiveLine, Effect::ReactiveKey, Effect::Starlight, Effect::Hurricane,
        Effect::Visor, Effect::SineWave, Effect::RainbowCircle, Effect::DigitalRain, Effect::Clouds,
        Effect::Meteor, Effect::Flowers, Effect::Accumulate, Effect::Surmount,
        Effect::BothWays, Effect::WindingPaths, Effect::TrialLight, Effect::FastFurious,
        Effect::Sectors, Effect::CustomMatrix, Effect::Off, Effect::SoundReactive,
    ];

    /// Accepts the profile value ("Color Wave"), the variant name or a loose spelling.
    pub fn parse(s: &str) -> Option<Effect> {
        let norm = |x: &str| x.to_lowercase().replace([' ', '_', '-', '&'], "");
        let want = norm(s);
        Effect::ALL.iter().copied().find(|e| {
            norm(serde_json::to_value(e).unwrap().as_str().unwrap()) == want
                || norm(&format!("{e:?}")) == want
        })
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, Default)]
pub enum ColorMode {
    #[default]
    #[serde(rename = "single")]
    Single,
    #[serde(rename = "multicolor")]
    Multicolor,
    #[serde(rename = "cycle")]
    Cycle,
    #[serde(rename = "random")]
    Random,
    #[serde(rename = "palette")]
    Palette,
}

impl ColorMode {
    pub fn parse(s: &str) -> Option<ColorMode> {
        serde_json::from_value(serde_json::Value::String(s.to_lowercase())).ok()
    }
}

fn default_effect() -> Effect {
    Effect::Static
}
fn default_100() -> u8 {
    100
}
fn default_50() -> u8 {
    50
}
fn default_secondary() -> Rgb {
    Rgb::new(255, 0, 85)
}

/// A layer of keys with its own lighting settings. The base group has no keys and
/// covers every key not claimed by a custom group; custom groups win over it.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct KeyGroup {
    pub id: String,
    #[serde(default)]
    pub name: String,
    pub color: Rgb,
    #[serde(default = "default_secondary")]
    pub secondary_color: Rgb,
    #[serde(default)]
    pub keys: Vec<String>,
    #[serde(default = "default_effect")]
    pub effect: Effect,
    #[serde(default)]
    pub color_mode: ColorMode,
    #[serde(default = "default_100")]
    pub brightness: u8,
    #[serde(default = "default_50")]
    pub speed: u8,
    #[serde(default)]
    pub is_base: bool,
}

impl KeyGroup {
    /// One still color: what a color sector can sit on.
    pub fn is_plain_color(&self) -> bool {
        self.effect == Effect::Static && self.color_mode == ColorMode::Single
    }

    pub fn base() -> KeyGroup {
        KeyGroup {
            id: BASE_ID.into(),
            name: "Todo el Teclado".into(),
            color: Rgb::new(0, 255, 200),
            secondary_color: default_secondary(),
            keys: vec![],
            effect: Effect::Static,
            color_mode: ColorMode::Single,
            brightness: 100,
            speed: 50,
            is_base: true,
        }
    }
}

pub const BASE_ID: &str = "base_group";

/// Where the user wants the lighting to live.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize, Default)]
#[serde(rename_all = "snake_case")]
pub enum Storage {
    /// The program picks: live from the PC only where the keyboard needs it.
    #[default]
    Auto,
    /// Saved in the keyboard: stays without the program, even on another PC.
    Keyboard,
    /// Live from the PC (keyboard RAM): needs the program running.
    Pc,
}

impl Storage {
    pub fn parse(s: &str) -> Option<Storage> {
        match s.trim().to_lowercase().as_str() {
            "auto" | "automatico" | "automático" | "a" => Some(Storage::Auto),
            "teclado" | "keyboard" | "t" => Some(Storage::Keyboard),
            "pc" | "ram" | "p" => Some(Storage::Pc),
            _ => None,
        }
    }

    pub fn label(self) -> &'static str {
        match self {
            Storage::Auto => "automático",
            Storage::Keyboard => "en el teclado",
            Storage::Pc => "en la PC (RAM)",
        }
    }
}

/// Everything that decides what a keyboard shows.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct LightingState {
    /// Base group first, then custom groups in creation order.
    pub groups: Vec<KeyGroup>,
    pub layout: String,
    #[serde(default)]
    pub stream_enabled: bool,
    #[serde(default)]
    pub storage: Storage,
}

impl LightingState {
    pub fn new(layout: &str) -> Self {
        LightingState { groups: vec![KeyGroup::base()], layout: layout.into(), stream_enabled: false, storage: Storage::Auto }
    }

    /// Keeps the invariant: exactly one base group, at index 0.
    pub fn normalize(&mut self) {
        let mut base = None;
        let mut rest = Vec::new();
        for mut g in self.groups.drain(..) {
            if g.is_base || g.id == BASE_ID {
                if base.is_none() {
                    g.id = BASE_ID.into();
                    g.is_base = true;
                    g.keys.clear();
                    base = Some(g);
                }
            } else {
                rest.push(g);
            }
        }
        self.groups.push(base.unwrap_or_else(KeyGroup::base));
        self.groups.extend(rest);
    }

    pub fn base(&self) -> &KeyGroup {
        &self.groups[0]
    }

    pub fn base_mut(&mut self) -> &mut KeyGroup {
        &mut self.groups[0]
    }

    pub fn custom(&self) -> &[KeyGroup] {
        &self.groups[1..]
    }

    pub fn has_active_groups(&self) -> bool {
        self.custom().iter().any(|g| !g.keys.is_empty())
    }

    pub fn group_for_key(&self, key: &str) -> Option<&KeyGroup> {
        self.custom().iter().find(|g| g.keys.iter().any(|k| k == key))
    }

    pub fn find(&self, id_or_name: &str) -> Option<usize> {
        let q = id_or_name.to_lowercase();
        self.groups.iter().position(|g| g.id.to_lowercase() == q || g.name.to_lowercase() == q)
    }

    pub fn create_group(&mut self, name: &str, color: Rgb) -> usize {
        let base = self.base().clone();
        let id = format!("group_{:08x}", fastrand_u32());
        self.groups.push(KeyGroup {
            id,
            name: name.into(),
            color,
            secondary_color: base.secondary_color,
            keys: vec![],
            effect: Effect::Static,
            color_mode: ColorMode::Single,
            brightness: base.brightness,
            speed: base.speed,
            is_base: false,
        });
        self.groups.len() - 1
    }

    pub fn delete_group(&mut self, idx: usize) -> bool {
        if idx == 0 || idx >= self.groups.len() {
            return false;
        }
        self.groups.remove(idx);
        true
    }

    /// Adds a key to one group; a key belongs to at most one custom group.
    pub fn add_key(&mut self, idx: usize, key: &str) {
        if idx == 0 || idx >= self.groups.len() {
            return;
        }
        for (i, g) in self.groups.iter_mut().enumerate().skip(1) {
            if i != idx {
                g.keys.retain(|k| k != key);
            }
        }
        if !self.groups[idx].keys.iter().any(|k| k == key) {
            self.groups[idx].keys.push(key.to_string());
        }
    }

    pub fn toggle_key(&mut self, idx: usize, key: &str) {
        if idx == 0 || idx >= self.groups.len() {
            return;
        }
        if self.groups[idx].keys.iter().any(|k| k == key) {
            self.groups[idx].keys.retain(|k| k != key);
        } else {
            self.add_key(idx, key);
        }
    }
}

fn fastrand_u32() -> u32 {
    use std::time::{SystemTime, UNIX_EPOCH};
    let n = SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_nanos()).unwrap_or(0);
    let mut x = (n as u64) ^ 0x9E37_79B9_7F4A_7C15;
    x ^= x >> 33;
    x = x.wrapping_mul(0xff51afd7ed558ccd);
    (x ^ (x >> 29)) as u32
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn exclusivity_and_toggle() {
        let mut s = LightingState::new("full_104");
        let a = s.create_group("A", Rgb::new(0, 255, 0));
        let b = s.create_group("B", Rgb::new(0, 0, 255));
        s.add_key(a, "KEY_W");
        s.add_key(b, "KEY_W");
        assert!(s.groups[a].keys.is_empty());
        assert_eq!(s.groups[b].keys, vec!["KEY_W"]);
        s.toggle_key(b, "KEY_W");
        assert!(!s.has_active_groups());
        assert!(!s.delete_group(0));
    }

    #[test]
    fn effect_names_match_python_profiles() {
        assert_eq!(serde_json::to_string(&Effect::FastFurious).unwrap(), "\"Fast & Furious\"");
        assert_eq!(Effect::parse("color wave"), Some(Effect::ColorWave));
        assert_eq!(Effect::parse("DigitalRain"), Some(Effect::DigitalRain));
        assert_eq!(ColorMode::parse("Palette"), Some(ColorMode::Palette));
    }

    #[test]
    fn normalize_puts_one_base_first() {
        let mut s = LightingState { groups: vec![], layout: "x".into(), stream_enabled: false, storage: Storage::Auto };
        let mut g = KeyGroup::base();
        g.id = "g1".into();
        g.is_base = false;
        s.groups.push(g);
        s.normalize();
        assert!(s.groups[0].is_base);
        assert_eq!(s.groups.len(), 2);
    }
}
