//! Software effects and the group compositor.
//!
//! Firmware runs one effect for the whole board; a group with its own effect only
//! exists if colors are computed per key on the host. Priority:
//! per-key override > custom group > base group.

use crate::color::{hsv, hue, Rgb};
use crate::layout::KeyGeom;
use crate::model::{ColorMode, Effect, KeyGroup, LightingState};
use std::collections::HashMap;
use std::f32::consts::TAU;

pub type Frame = HashMap<String, Rgb>;

/// Effects shown as their plain color when the keyboard cannot animate per key:
/// any single instant of them may be black or a meaningless fragment.
fn shown_as_color_in_snapshot(e: Effect) -> bool {
    matches!(
        e,
        Effect::Breathing | Effect::Accumulate | Effect::Visor | Effect::TrialLight
            | Effect::BothWays | Effect::Surmount | Effect::Meteor | Effect::DigitalRain
            | Effect::Starlight | Effect::Flowers | Effect::Clouds | Effect::SoundReactive
    )
}

fn is_static(e: Effect) -> bool {
    matches!(
        e,
        Effect::Static | Effect::Off | Effect::Sectors | Effect::CustomMatrix
            | Effect::ReactiveRipple | Effect::ReactiveLine | Effect::ReactiveKey
    )
}

pub fn is_animated(g: &KeyGroup) -> bool {
    match g.effect {
        Effect::Off => false,
        e if is_static(e) => matches!(g.color_mode, ColorMode::Cycle | ColorMode::Random),
        _ => true,
    }
}

pub fn frame_is_animated(s: &LightingState) -> bool {
    is_animated(s.base()) || s.custom().iter().any(|g| !g.keys.is_empty() && is_animated(g))
}

pub fn uses_audio(s: &LightingState) -> bool {
    s.groups.iter().any(|g| (g.is_base || !g.keys.is_empty()) && g.effect == Effect::SoundReactive)
}

#[inline]
fn frac(v: f32) -> f32 {
    v - v.floor()
}

/// Deterministic pseudo-random value in [0, 1).
fn rand01(a: &str, b: u64) -> f32 {
    let mut h: u64 = 0xcbf29ce484222325;
    for byte in a.bytes().chain(b.to_le_bytes()) {
        h ^= byte as u64;
        h = h.wrapping_mul(0x100000001b3);
    }
    (h >> 40) as f32 / (1u64 << 24) as f32
}

fn rate(speed: u8) -> f32 {
    0.08 + 1.6 * (speed.min(100) as f32 / 100.0)
}

fn base_color(g: &KeyGroup, k: &KeyGeom, t: f32, rate: f32) -> Rgb {
    match g.color_mode {
        ColorMode::Multicolor => hue(k.x * 0.85),
        ColorMode::Cycle => hue(t * rate * 0.12),
        ColorMode::Random => hue(rand01(&k.id, (t * rate * 0.35) as u64)),
        ColorMode::Palette => g.color.mix(g.secondary_color, k.x),
        ColorMode::Single => g.color,
    }
}

/// Colors of one group's effect for the given keys at time `t` (seconds).
pub fn render_group(
    g: &KeyGroup,
    keys: &[&KeyGeom],
    t: f32,
    audio: f32,
    zones: &HashMap<String, Rgb>,
    snapshot: bool,
    out: &mut Frame,
) {
    let eff = if snapshot && shown_as_color_in_snapshot(g.effect) { Effect::Static } else { g.effect };
    if eff == Effect::Off || g.brightness == 0 {
        for k in keys {
            out.insert(k.id.clone(), Rgb::BLACK);
        }
        return;
    }
    let r = rate(g.speed);
    let bright = g.brightness.min(100) as f32 / 100.0;
    for k in keys {
        let base = base_color(g, k, t, r);
        let wave_single = |phase: f32| base.scale(0.15 + 0.85 * (0.5 + 0.5 * (TAU * phase).sin()));
        let c = match eff {
            Effect::Static | Effect::CustomMatrix | Effect::ReactiveRipple | Effect::ReactiveLine | Effect::ReactiveKey => base,
            Effect::Sectors => *zones.get(&k.zone).unwrap_or(&base),
            Effect::Breathing => base.scale(0.5 - 0.5 * (TAU * r * 0.5 * t).cos()),
            Effect::Accumulate => {
                if k.x <= frac(t * r * 0.25) { base } else { base.scale(0.08) }
            }
            Effect::SpectrumCycle => hue(t * r * 0.15),
            Effect::ColorWave | Effect::WindingPaths | Effect::FastFurious => {
                let mul = if eff == Effect::FastFurious { 2.2 } else { 1.0 };
                let mut phase = k.x - t * r * 0.45 * mul;
                if eff == Effect::WindingPaths {
                    phase += 0.25 * (TAU * (k.y + t * r * 0.1)).sin();
                }
                if g.color_mode == ColorMode::Single { wave_single(phase) } else { hue(phase) }
            }
            Effect::RainbowCircle | Effect::Hurricane => {
                let (dx, dy) = (k.x - 0.5, (k.y - 0.5) * 0.45);
                let mut phase = (dx * dx + dy * dy).sqrt() * 1.6 - t * r * 0.35;
                if eff == Effect::Hurricane {
                    phase += dy.atan2(dx) / TAU;
                }
                if g.color_mode == ColorMode::Single && eff == Effect::Hurricane { wave_single(phase) } else { hue(phase) }
            }
            Effect::Visor | Effect::TrialLight => {
                let pos = 0.5 + 0.5 * (TAU * r * 0.3 * t).sin();
                let width = if eff == Effect::Visor { 0.14 } else { 0.07 };
                base.scale((1.0 - (k.x - pos).abs() / width).max(0.04))
            }
            Effect::BothWays => {
                let pos = frac(t * r * 0.3) * 0.5;
                let d = (k.x - pos).abs().min((k.x - (1.0 - pos)).abs());
                base.scale((1.0 - d / 0.1).max(0.04))
            }
            Effect::Surmount => {
                let dist = ((k.x - 0.5).powi(2) + ((k.y - 0.5) * 0.45).powi(2)).sqrt();
                let ring = frac(dist * 2.5 - t * r * 0.4);
                base.scale(if ring < 0.35 { (1.0 - ring / 0.35).max(0.05) } else { 0.05 })
            }
            Effect::Meteor => {
                let head = frac(t * r * 0.35 + rand01("row", k.row as u64) * 0.6) * 1.4 - 0.2;
                let d = head - k.x;
                base.scale(if (0.0..0.3).contains(&d) { 1.0 - d / 0.3 } else { 0.03 })
            }
            Effect::DigitalRain => {
                let seed = rand01("rain", (k.x * 40.0).round() as u64);
                let head = frac(t * r * 0.4 * (0.6 + 0.8 * seed) + seed) * 1.7 - 0.35;
                let d = head - k.y;
                if (0.0..0.12).contains(&d) {
                    base.mix(Rgb::WHITE, 0.55)
                } else if (0.0..0.6).contains(&d) {
                    base.scale(1.0 - d / 0.6)
                } else {
                    base.scale(0.02)
                }
            }
            Effect::Starlight | Effect::Flowers => {
                let seed = rand01("star", k.row as u64 * 1000 + (k.x * 1000.0) as u64);
                let tw = (TAU * (t * r * 0.35 * (0.5 + seed) + seed)).sin().max(0.0).powi(3);
                if eff == Effect::Flowers {
                    let b = if g.color_mode == ColorMode::Single { base } else { hue(seed) };
                    b.scale(0.15 + 0.85 * tw)
                } else {
                    base.scale(0.03 + 0.97 * tw)
                }
            }
            Effect::Clouds => {
                let v = 0.5 + 0.25 * (TAU * (k.x * 1.3 - t * r * 0.12)).sin()
                    + 0.25 * (TAU * (k.y * 0.9 + k.x * 0.4 + t * r * 0.07)).sin();
                base.scale(0.15 + 0.85 * v)
            }
            Effect::SoundReactive => {
                let lvl = audio.clamp(0.0, 1.0);
                let height = 1.0 - k.y;
                if lvl > 0.0 && height <= lvl + 1e-6 {
                    if g.color_mode == ColorMode::Single { base.scale(0.35 + 0.65 * lvl) } else { hsv(0.33 - 0.33 * height, 1.0, 1.0) }
                } else {
                    Rgb::BLACK
                }
            }
            Effect::Off => Rgb::BLACK,
        };
        out.insert(k.id.clone(), if bright < 1.0 { c.scale(bright) } else { c });
    }
}

/// The color of every key, groups first. `snapshot`: one still frame for boards
/// that can only hold static per-key colors.
pub fn render_frame(
    s: &LightingState,
    geometry: &[KeyGeom],
    t: f32,
    audio: f32,
    zones: &HashMap<String, Rgb>,
    snapshot: bool,
) -> Frame {
    let mut owner: HashMap<&str, usize> = HashMap::new();
    for (i, g) in s.groups.iter().enumerate().skip(1) {
        for k in &g.keys {
            owner.entry(k.as_str()).or_insert(i);
        }
    }
    let mut buckets: Vec<Vec<&KeyGeom>> = vec![Vec::new(); s.groups.len()];
    for k in geometry {
        buckets[*owner.get(k.id.as_str()).unwrap_or(&0)].push(k);
    }
    let mut out = Frame::with_capacity(geometry.len());
    for (i, keys) in buckets.iter().enumerate() {
        if !keys.is_empty() {
            render_group(&s.groups[i], keys, t, audio, zones, snapshot, &mut out);
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::layout;

    const GREEN: Rgb = Rgb::new(0, 255, 0);
    const RED: Rgb = Rgb::new(255, 0, 0);

    fn wasd() -> LightingState {
        let mut s = LightingState::new("full_104");
        s.base_mut().color = RED;
        let i = s.create_group("WASD", GREEN);
        for k in ["KEY_W", "KEY_A", "KEY_S", "KEY_D"] {
            s.add_key(i, k);
        }
        s
    }

    fn frame(s: &LightingState, t: f32, snapshot: bool) -> Frame {
        render_frame(s, &layout::get(&s.layout).geometry, t, 0.0, &HashMap::new(), snapshot)
    }

    #[test]
    fn groups_have_priority() {
        let s = wasd();
        let f = frame(&s, 0.0, false);
        assert_eq!(f["KEY_W"], GREEN);
        assert_eq!(f["KEY_SPACE"], RED);
        assert_eq!(f.len(), 104);
    }

    #[test]
    fn group_effect_independent_from_base() {
        let mut s = wasd();
        s.base_mut().effect = Effect::ColorWave;
        s.base_mut().color_mode = ColorMode::Multicolor;
        s.groups[1].effect = Effect::Breathing;
        let f0 = frame(&s, 0.0, false);
        assert_eq!(f0["KEY_W"], Rgb::BLACK);
        assert_ne!(f0["KEY_SPACE"], Rgb::BLACK);
        let peak = 1.0 / (rate(s.groups[1].speed) * 0.5) / 2.0;
        assert_eq!(frame(&s, peak, false)["KEY_W"], GREEN);
        let before = frame(&s, 1.234, false)["KEY_W"];
        s.base_mut().effect = Effect::DigitalRain;
        assert_eq!(frame(&s, 1.234, false)["KEY_W"], before);
    }

    #[test]
    fn snapshot_shows_animated_group_color() {
        let mut s = wasd();
        s.base_mut().effect = Effect::Breathing;
        s.groups[1].effect = Effect::Breathing;
        let f = frame(&s, 0.0, true);
        assert_eq!(f["KEY_W"], GREEN);
        assert_eq!(f["KEY_SPACE"], RED);
    }

    #[test]
    fn every_effect_renders() {
        let geo = &layout::get("full_104").geometry;
        let mut s = LightingState::new("full_104");
        for e in Effect::ALL {
            for cm in [ColorMode::Single, ColorMode::Multicolor, ColorMode::Cycle, ColorMode::Random, ColorMode::Palette] {
                s.base_mut().effect = e;
                s.base_mut().color_mode = cm;
                for t in [0.0, 0.37, 5.0] {
                    assert_eq!(render_frame(&s, geo, t, 0.6, &HashMap::new(), false).len(), 104);
                }
            }
        }
    }

    #[test]
    fn brightness_and_off() {
        let mut s = wasd();
        s.groups[1].brightness = 50;
        assert_eq!(frame(&s, 0.0, false)["KEY_W"], Rgb::new(0, 127, 0));
        s.groups[1].effect = Effect::Off;
        assert_eq!(frame(&s, 0.0, false)["KEY_W"], Rgb::BLACK);
    }
}
