//! What the engine knows about one keyboard besides its driver: capabilities,
//! lighting state, and how a composed frame maps onto its LEDs.

use crate::color::Rgb;
use crate::drivers::{load_calibration, Groups};
use crate::effects::{frame_is_animated, render_frame, Frame};
use crate::layout::{self, Layout};
use crate::model::{ColorMode, Effect, LightingState, Storage};
use serde::Serialize;
use std::borrow::Cow;
use std::collections::HashMap;
use std::sync::Arc;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Strategy {
    /// No group owns keys: the firmware runs the base effect.
    Native,
    /// One still per-key frame (flash-backed boards).
    Snapshot,
    /// Live per-key frames.
    Stream,
}

#[derive(Clone, Debug, Serialize)]
pub struct Caps {
    pub max_stream_fps: u32,
    pub always_streams: bool,
    /// With `Static`, groups are plain-color sectors, shown only over a plain-color base.
    pub groups: Groups,
    pub effects: &'static [Effect],
    pub led_probe_safe: bool,
    pub led_count: usize,
    pub note: &'static str,
}

#[derive(Clone, Debug, Serialize)]
pub struct Info {
    pub id: String,
    pub name: String,
    pub node: String,
    pub vid: u16,
    pub pid: u16,
    pub profile_key: &'static str,
    pub caps: Caps,
}

pub struct Keyboard {
    pub info: Info,
    pub driver_map: HashMap<String, u16>,
    pub state: LightingState,
    pub calibration: HashMap<String, u16>,
}

impl Keyboard {
    pub fn new(info: Info, driver_map: HashMap<String, u16>, state: LightingState) -> Self {
        let mut kb = Keyboard { info, driver_map, state, calibration: HashMap::new() };
        kb.reload_calibration();
        kb
    }

    pub fn layout(&self) -> Arc<Layout> {
        layout::get(&self.state.layout)
    }

    pub fn reload_calibration(&mut self) {
        self.calibration = load_calibration(self.info.vid, self.info.pid, &self.layout().id);
    }

    pub fn led_slots(&self) -> usize {
        let l = self.layout();
        if l.led_count > 0 { l.led_count } else { self.info.caps.led_count }
    }

    /// driver default < layout module < user calibration.
    pub fn led_index_map(&self) -> HashMap<String, u16> {
        let l = self.layout();
        let mut m = if l.leds_exclusive { HashMap::new() } else { self.driver_map.clone() };
        m.extend(l.leds.iter().map(|(k, v)| (k.clone(), *v)));
        // A LED the user calibrated belongs to that key only.
        m.retain(|_, v| !self.calibration.values().any(|c| c == v));
        m.extend(self.calibration.iter().map(|(k, v)| (k.clone(), *v)));
        m
    }

    /// The keyboard can show per-key colors live from its RAM (nothing is written to
    /// its memory). Only then "en la PC" is possible.
    pub fn pc_available(&self) -> bool {
        self.info.caps.always_streams
    }

    /// The state as this board shows it. Where groups are only color sectors, they are
    /// plain colors, and are left out (but stay saved) while the base has another effect.
    fn shown(&self) -> Cow<'_, LightingState> {
        if self.info.caps.groups == Groups::Full || self.state.custom().is_empty() {
            return Cow::Borrowed(&self.state);
        }
        let mut s = self.state.clone();
        if s.base().is_plain_color() {
            for g in &mut s.groups[1..] {
                g.effect = Effect::Static;
                g.color_mode = ColorMode::Single;
            }
        } else {
            s.groups.truncate(1);
        }
        Cow::Owned(s)
    }

    fn groups_shown(&self) -> bool {
        self.shown().has_active_groups()
    }

    pub fn strategy(&self) -> Strategy {
        let pref = self.state.storage;
        let live = self.pc_available() && self.info.caps.max_stream_fps > 0;
        if !self.groups_shown() {
            // Firmware shows these wrong or dark (seen on camera on a K585), so boards
            // with live RAM colors get them rendered by the host unless told otherwise.
            let e = self.state.base().effect;
            let broken = matches!(e, Effect::Meteor | Effect::Accumulate | Effect::Visor | Effect::SineWave
                | Effect::BothWays | Effect::Surmount | Effect::TrialLight);
            match pref {
                Storage::Pc if live => Strategy::Stream,
                Storage::Auto if broken && live => Strategy::Stream,
                _ => Strategy::Native,
            }
        } else {
            match pref {
                Storage::Keyboard => Strategy::Snapshot,
                Storage::Pc if live => Strategy::Stream,
                _ if self.info.caps.always_streams => Strategy::Stream,
                _ if self.state.stream_enabled && self.info.caps.max_stream_fps > 0 && frame_is_animated(&self.shown()) => Strategy::Stream,
                _ => Strategy::Snapshot,
            }
        }
    }

    /// "teclado" or "pc": where the lighting lives right now.
    pub fn runs_on(&self) -> &'static str {
        if self.strategy() == Strategy::Stream { "pc" } else { "teclado" }
    }

    /// Plain words for the user: where it runs, what that means, and caveats.
    pub fn runs_on_note(&self) -> String {
        let mut s = if self.runs_on() == "pc" {
            "Corre EN LA PC (RAM del teclado): necesita PeriphericsRGB abierto. Si lo cierras, \
             se guarda en el teclado una versión fija."
                .to_string()
        } else {
            "Corre EN EL TECLADO: queda guardado aunque cierres PeriphericsRGB o lo conectes a otra PC.".to_string()
        };
        if self.runs_on() == "teclado" && self.strategy() == Strategy::Snapshot {
            if !self.pc_available() {
                s.push_str(" Los colores por tecla se graban en su memoria: cada cambio tarda unos segundos.");
            }
            if self.groups_shown() && crate::effects::is_animated(self.state.base()) {
                s.push_str(" Mientras haya grupos, este teclado no puede animar: el efecto de todo \
                     el teclado también se queda quieto (cambiar efecto o velocidad no se nota). \
                     Borra los grupos para que vuelva a moverse.");
            } else if frame_is_animated(&self.shown()) {
                s.push_str(" En este teclado los grupos no se animan: se notan su color, brillo y teclas, no el movimiento.");
            }
        }
        if self.state.storage == Storage::Pc && !self.pc_available() {
            s.push_str(" (Pediste «en la PC», pero este teclado no puede: todo va a su memoria.)");
        }
        s
    }

    pub fn render(&self, t: f32, audio: f32, snapshot: bool) -> Frame {
        render_frame(&self.shown(), &self.layout().geometry, t, audio, &HashMap::new(), snapshot)
    }

    /// Dense LED buffer. LEDs of keys the map does not know get the background
    /// color (most common color outside groups) instead of staying dark.
    pub fn frame_to_leds(&self, frame: &Frame) -> Vec<Rgb> {
        let mut counts: HashMap<Rgb, usize> = HashMap::new();
        for (k, c) in frame {
            if self.state.group_for_key(k).is_none() {
                *counts.entry(*c).or_default() += 1;
            }
        }
        let bg = counts.into_iter().max_by_key(|(_, n)| *n).map(|(c, _)| c).unwrap_or(Rgb::BLACK);
        let slots = self.led_slots();
        let mut leds = vec![None; slots];
        for (k, idx) in self.led_index_map() {
            if let (Some(c), true) = (frame.get(&k), (idx as usize) < slots) {
                leds[idx as usize] = Some(*c);
            }
        }
        leds.into_iter().map(|c| c.unwrap_or(bg)).collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::drivers::evision;

    fn kb(layout: &str, always: bool) -> Keyboard {
        let caps = Caps { max_stream_fps: 30, always_streams: always, groups: Groups::Full, effects: &Effect::ALL, led_probe_safe: true, led_count: 126, note: "" };
        let info = Info { id: "t".into(), name: "t".into(), node: "".into(), vid: 0xFFFF, pid: 0xFFFF, profile_key: "evision", caps };
        Keyboard::new(info, evision::led_map().clone(), LightingState::new(layout))
    }

    #[test]
    fn strategy_and_led_mapping() {
        let mut k = kb("full_104", false);
        assert_eq!(k.strategy(), Strategy::Native);
        k.state.base_mut().color = Rgb::new(255, 0, 0);
        let g = k.state.create_group("WASD", Rgb::new(0, 255, 0));
        k.state.add_key(g, "KEY_W");
        assert_eq!(k.strategy(), Strategy::Snapshot);
        let leds = k.frame_to_leds(&k.render(0.0, 0.0, true));
        assert_eq!(leds.len(), 126);
        assert_eq!(leds[44], Rgb::new(0, 255, 0));
        assert_eq!(leds[125], Rgb::new(255, 0, 0)); // unmapped slot gets the background
        let mut r = kb("full_104", true);
        assert_eq!(r.strategy(), Strategy::Native);
        r.state.base_mut().effect = Effect::Visor;
        assert_eq!(r.strategy(), Strategy::Stream);
        assert_eq!(r.runs_on(), "pc");
        r.state.storage = Storage::Keyboard;
        assert_eq!(r.strategy(), Strategy::Native);
        let g = r.state.create_group("WASD", Rgb::new(0, 255, 0));
        r.state.add_key(g, "KEY_W");
        assert_eq!((r.strategy(), r.runs_on()), (Strategy::Snapshot, "teclado"));
        r.state.storage = Storage::Pc;
        assert_eq!(r.strategy(), Strategy::Stream);
        // A flash-only board cannot run on the PC, whatever the user asked.
        k.state.storage = Storage::Pc;
        assert_eq!(k.strategy(), Strategy::Snapshot);
        assert!(k.runs_on_note().contains("no puede"));
    }

    #[test]
    fn color_sectors_only_over_a_plain_color() {
        let (red, green) = (Rgb::new(255, 0, 0), Rgb::new(0, 255, 0));
        let mut k = kb("full_104", false);
        k.info.caps.groups = Groups::Static;
        k.state.base_mut().color = red;
        let g = k.state.create_group("WASD", green);
        k.state.add_key(g, "KEY_W");
        // Whatever effect it was saved with, a sector is its plain color.
        k.state.groups[g].effect = Effect::ColorWave;
        k.state.groups[g].color_mode = ColorMode::Multicolor;
        assert_eq!(k.strategy(), Strategy::Snapshot);
        let f = k.render(0.0, 0.0, true);
        assert_eq!((f["KEY_W"], f["KEY_P"]), (green, red));
        assert!(!k.runs_on_note().contains("no se animan"));
        // A moving base runs in the firmware, untouched by the sectors.
        k.state.base_mut().effect = Effect::SineWave;
        assert_eq!(k.strategy(), Strategy::Native);
        k.state.base_mut().effect = Effect::Static;
        k.state.base_mut().color_mode = ColorMode::Multicolor;
        assert_eq!(k.strategy(), Strategy::Native);
        assert_eq!(k.state.custom().len(), 1, "saved sectors are kept");
    }

    #[test]
    fn exclusive_layout_ignores_driver_map() {
        let k = kb("redragon_k585", true);
        let m = k.led_index_map();
        assert_eq!(m.get("KEY_Q"), Some(&10));
        assert_eq!((m["KEY_W"], m["KEY_B"], m["KEY_FN"]), (18, 52, 85));
        assert_eq!(k.led_slots(), 86);
    }
}
