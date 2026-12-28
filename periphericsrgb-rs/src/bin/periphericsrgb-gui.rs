#![cfg_attr(windows, windows_subsystem = "windows")]
//! periphericsrgb-gui: desktop window for periphericsrgbd. Live preview of the composed frame,
//! click keys to build groups, and edit the whole-keyboard effect and each group's
//! own effect. Everything goes through the periphericsrgbd socket; the window drives no
//! hardware itself, so closing it changes nothing on the keyboards.

use periphericsrgb::color::Rgb;
use periphericsrgb::{ipc, service};
use periphericsrgb::layout;
use periphericsrgb::model::{ColorMode, Effect, LightingState, Storage};
use serde_json::{json, Value};
use slint::{Color, Model, ModelRc, SharedString, Timer, TimerMode, VecModel};
use std::cell::RefCell;
use std::rc::Rc;
use std::time::{Duration, Instant};

slint::include_modules!();

const EFFECTS: [(Effect, &str); 24] = [
    (Effect::Static, "💡 Estático"),
    (Effect::Breathing, "🌬️ Respiración"),
    (Effect::ColorWave, "🌊 Olas de color"),
    (Effect::SpectrumCycle, "🔮 Ciclo de espectro"),
    (Effect::RainbowCircle, "💫 Círculo arcoíris"),
    (Effect::DigitalRain, "🌧️ Lluvia Matrix"),
    (Effect::Meteor, "🌠 Meteorito"),
    (Effect::Clouds, "☁️ Nubes"),
    (Effect::Flowers, "🌸 Florecimiento"),
    (Effect::Starlight, "✨ Estrellas"),
    (Effect::Hurricane, "🌀 Huracán"),
    (Effect::SineWave, "〰️ Onda senoidal"),
    (Effect::Visor, "👁️ Visor"),
    (Effect::FastFurious, "🚀 Rápido y furioso"),
    (Effect::WindingPaths, "🛤️ Caminos sinuosos"),
    (Effect::TrialLight, "⚖️ Juicio de luz"),
    (Effect::Surmount, "⛰️ Centro a extremos"),
    (Effect::BothWays, "↔️ Doble dirección"),
    (Effect::Accumulate, "🔋 Acumulación"),
    (Effect::ReactiveRipple, "💧 Reactivo ondas"),
    (Effect::ReactiveLine, "⚡ Reactivo línea"),
    (Effect::ReactiveKey, "👆 Reactivo tecla"),
    (Effect::SoundReactive, "🔊 Sonido"),
    (Effect::Off, "⛔ Apagado"),
];

const MODES: [(ColorMode, &str); 5] = [
    (ColorMode::Single, "Color único"),
    (ColorMode::Multicolor, "Arcoíris (varios a la vez)"),
    (ColorMode::Cycle, "Arcoíris sincronizado"),
    (ColorMode::Random, "Colores aleatorios"),
    (ColorMode::Palette, "Paleta bicolor"),
];

/// Groups on a keyboard that only stores a still picture: anything else looks like these.
const STILL_EFFECTS: [(Effect, &str); 2] = [(Effect::Static, "💡 Fijo"), (Effect::Off, "⛔ Apagado")];
const STILL_MODES: [(ColorMode, &str); 4] = [
    (ColorMode::Single, "Color único"),
    (ColorMode::Multicolor, "Arcoíris (varios a la vez)"),
    (ColorMode::Random, "Colores aleatorios"),
    (ColorMode::Palette, "Paleta bicolor"),
];

const STORAGES: [(Storage, &str); 3] = [
    (Storage::Auto, "Automático"),
    (Storage::Keyboard, "En el teclado"),
    (Storage::Pc, "En la PC (en vivo)"),
];

const PALETTE: [Rgb; 12] = [
    Rgb::new(255, 0, 0), Rgb::new(255, 120, 0), Rgb::new(255, 200, 0), Rgb::new(0, 255, 100),
    Rgb::new(0, 255, 0), Rgb::new(0, 255, 200), Rgb::new(0, 200, 255), Rgb::new(0, 0, 255),
    Rgb::new(157, 0, 255), Rgb::new(255, 0, 200), Rgb::new(255, 0, 85), Rgb::new(255, 255, 255),
];

const PREVIEW_W: f32 = 1040.0;
const PREVIEW_MAX_H: f32 = 280.0;
const SEND_DELAY: Duration = Duration::from_millis(150);
const SYNC_EVERY: Duration = Duration::from_millis(500);

fn to_color(c: Rgb) -> Color {
    Color::from_rgb_u8(c.r, c.g, c.b)
}

fn from_color(c: Color) -> Rgb {
    Rgb::new(c.red(), c.green(), c.blue())
}

fn hue_of(c: Rgb) -> f32 {
    let (r, g, b) = (c.r as f32, c.g as f32, c.b as f32);
    let (max, min) = (r.max(g).max(b), r.min(g).min(b));
    if max == min {
        return 0.0;
    }
    let d = max - min;
    let h = if max == r {
        ((g - b) / d).rem_euclid(6.0)
    } else if max == g {
        (b - r) / d + 2.0
    } else {
        (r - g) / d + 4.0
    };
    h / 6.0
}

fn strings(v: impl IntoIterator<Item = String>) -> ModelRc<SharedString> {
    ModelRc::new(VecModel::from(v.into_iter().map(SharedString::from).collect::<Vec<_>>()))
}

struct Kb {
    id: String,
    pc_available: bool,
    /// Groups are only color sectors over a plain color.
    sectors_only: bool,
    /// Whole-keyboard effects offered for it.
    effects: Vec<(Effect, &'static str)>,
}

struct App {
    ui: slint::Weak<AppWindow>,
    kbs: Vec<Kb>,
    cur: usize,
    state: Option<LightingState>,
    /// Index into state.groups (>= 1) of the selected group.
    active: Option<usize>,
    dirty: Option<Instant>,
    key_ids: Vec<String>,
    keys: Rc<VecModel<KeyItem>>,
    profiles: Vec<String>,
    connected: bool,
    last_retry: Instant,
    last_sync: Instant,
}

impl App {
    fn ui(&self) -> AppWindow {
        self.ui.upgrade().expect("window")
    }

    fn sectors_only(&self) -> bool {
        self.kbs.get(self.cur).is_some_and(|k| k.sectors_only)
    }

    /// Groups can be seen and edited now.
    fn groups_allowed(&self) -> bool {
        !self.sectors_only() || self.state.as_ref().is_some_and(|s| s.base().is_plain_color())
    }

    /// Adds an empty group and selects it.
    fn new_group(&mut self) -> Option<usize> {
        let word = if self.sectors_only() { "Sector" } else { "Grupo" };
        let st = self.state.as_mut()?;
        let n = st.custom().len();
        let g = st.create_group(&format!("{word} {}", n + 1), PALETTE[(n * 5 + 3) % PALETTE.len()]);
        self.active = Some(g);
        self.active
    }

    /// Effects and color modes offered for groups on the current keyboard.
    fn group_options(&self) -> (&'static [(Effect, &'static str)], &'static [(ColorMode, &'static str)]) {
        if self.sectors_only() {
            (&STILL_EFFECTS[..1], &MODES[..1])
        } else if self.kbs.get(self.cur).is_some_and(|k| !k.pc_available) {
            (&STILL_EFFECTS, &STILL_MODES)
        } else {
            (&EFFECTS, &MODES)
        }
    }

    fn call(&mut self, req: Value) -> Option<Value> {
        match ipc::request(&req) {
            Ok(r) if r["ok"] == true => {
                self.connected = true;
                Some(r)
            }
            Ok(r) => {
                self.ui().set_status(format!("⚠️ {}", r["error"].as_str().unwrap_or("error")).into());
                None
            }
            Err(e) => {
                self.connected = false;
                let how = if cfg!(windows) { "Cierra esta ventana y vuelve a abrirla" } else { "Inícialo con: periphericsrgb start" };
                self.ui().set_status(format!("⚠️ No hay conexión con periphericsrgbd ({e}). {how}").into());
                None
            }
        }
    }

    /// Reads keyboards and profiles from the daemon and shows the current keyboard.
    fn connect(&mut self) {
        let Some(list) = self.call(json!({ "cmd": "list" })) else { return };
        let arr = list["keyboards"].as_array().cloned().unwrap_or_default();
        self.kbs = arr
            .iter()
            .map(|k| Kb {
                id: k["info"]["id"].as_str().unwrap_or("").to_string(),
                pc_available: k["pc_available"].as_bool().unwrap_or(false),
                sectors_only: k["info"]["caps"]["groups"] == "static",
                effects: match serde_json::from_value::<Vec<Effect>>(k["info"]["caps"]["effects"].clone()) {
                    Ok(own) => EFFECTS.iter().filter(|(e, _)| own.contains(e)).copied().collect(),
                    Err(_) => EFFECTS.to_vec(),
                },
            })
            .collect();
        let names: Vec<String> = arr
            .iter()
            .map(|k| format!("⌨️ {}", k["info"]["name"].as_str().unwrap_or("?")))
            .collect();
        let ui = self.ui();
        ui.set_keyboards(strings(names));
        self.cur = self.cur.min(self.kbs.len().saturating_sub(1));
        ui.set_keyboard(self.cur as i32);
        if let Some(p) = self.call(json!({ "cmd": "profiles" })) {
            self.profiles = p["profiles"].as_array().map(|a| a.iter().filter_map(|v| v.as_str().map(str::to_string)).collect()).unwrap_or_default();
            let active = p["active"].as_str().unwrap_or("");
            let ui = self.ui();
            ui.set_profiles(strings(self.profiles.clone()));
            ui.set_profile(self.profiles.iter().position(|n| n == active).unwrap_or(0) as i32);
        }
        if self.kbs.is_empty() {
            self.ui().set_status("No se encontró ningún teclado compatible.".into());
            return;
        }
        self.load_keyboard();
    }

    fn load_keyboard(&mut self) {
        let Some(kb) = self.kbs.get(self.cur) else { return };
        let id = kb.id.clone();
        let Some(r) = self.call(json!({ "cmd": "get", "kb": id })) else { return };
        let Ok(st) = serde_json::from_value::<LightingState>(r["state"].clone()) else { return };
        self.state = Some(st);
        self.ui().set_sectors_only(self.sectors_only());
        self.ui().set_effects(strings(self.kbs[self.cur].effects.iter().map(|e| e.1.to_string())));
        self.active = if self.state.as_ref().unwrap().groups.len() > 1 { Some(1) } else { None };
        let (effects, modes) = self.group_options();
        let ui = self.ui();
        ui.set_grp_effects(strings(effects.iter().map(|e| e.1.to_string())));
        ui.set_grp_modes(strings(modes.iter().map(|m| m.1.to_string())));
        ui.set_grp_animated(effects.len() > STILL_EFFECTS.len());
        self.rebuild_keys();
        self.refresh_all();
        self.refresh_status();
    }

    fn refresh_status(&mut self) {
        let id = match self.kbs.get(self.cur) { Some(k) => k.id.clone(), None => return };
        if let Some(list) = self.call(json!({ "cmd": "list" })) {
            if let Some(k) = list["keyboards"].as_array().and_then(|a| a.iter().find(|k| k["info"]["id"] == id.as_str())) {
                let ui = self.ui();
                ui.set_runs_on(k["runs_on_note"].as_str().unwrap_or("").into());
                let mut status = format!("{} · {}", k["info"]["node"].as_str().unwrap_or(""), k["info"]["caps"]["note"].as_str().unwrap_or(""));
                if let Some(e) = k["error"].as_str() {
                    status = format!("⚠️ Último error del teclado: {e}");
                }
                ui.set_status(status.into());
            }
        }
    }

    fn rebuild_keys(&mut self) {
        let Some(st) = &self.state else { return };
        let l = layout::get(&st.layout);
        let unit = (PREVIEW_W / l.width).min(PREVIEW_MAX_H / l.rows as f32);
        let ox = (PREVIEW_W - unit * l.width) / 2.0;
        let gap = unit * 0.08;
        self.key_ids = l.keys.iter().map(|k| k.id.clone()).collect();
        let items: Vec<KeyItem> = l
            .keys
            .iter()
            .map(|k| KeyItem {
                label: k.label.clone().into(),
                x: ox + k.x * unit + gap / 2.0,
                y: k.row as f32 * unit + gap / 2.0 + 6.0,
                w: k.w * unit - gap,
                h: unit - gap,
                fill: Color::from_rgb_u8(22, 27, 34),
                ring: Color::from_rgb_u8(48, 54, 61),
                ring_w: 1.0,
                dark_text: false,
            })
            .collect();
        self.keys.set_vec(items);
        let ui = self.ui();
        ui.set_preview_h(unit * l.rows as f32 + 12.0);
        let layouts = layout::all();
        ui.set_layouts(strings(layouts.iter().map(|l| l.name.clone())));
        ui.set_layout_index(layouts.iter().position(|x| x.id == l.id).unwrap_or(0) as i32);
        self.refresh_rings();
    }

    /// Key outlines: white for the selected group, the group's color for others.
    fn refresh_rings(&mut self) {
        let allowed = self.groups_allowed();
        let Some(st) = &self.state else { return };
        for (i, id) in self.key_ids.iter().enumerate() {
            let Some(mut item) = self.keys.row_data(i) else { continue };
            let owner = st.groups.iter().enumerate().skip(1).filter(|_| allowed).find(|(_, g)| g.keys.iter().any(|k| k == id));
            (item.ring, item.ring_w) = match owner {
                Some((gi, _)) if Some(gi) == self.active => (Color::from_rgb_u8(255, 255, 255), 2.5),
                Some((_, g)) => (to_color(g.color), 1.5),
                None => (Color::from_rgb_u8(48, 54, 61), 1.0),
            };
            self.keys.set_row_data(i, item);
        }
    }

    fn refresh_all(&mut self) {
        let Some(st) = self.state.clone() else { return };
        let ui = self.ui();
        let b = st.base();
        let own = self.kbs.get(self.cur).map_or(&EFFECTS[..], |k| &k.effects);
        // -1 (nothing selected): saved with an effect this keyboard does not offer.
        ui.set_base_effect(own.iter().position(|(e, _)| *e == b.effect).map_or(-1, |i| i as i32));
        ui.set_base_mode(MODES.iter().position(|(m, _)| *m == b.color_mode).unwrap_or(0) as i32);
        ui.set_base_color(to_color(b.color));
        ui.set_base_hex(b.color.to_hex().into());
        ui.set_base_color2(to_color(b.secondary_color));
        ui.set_base_hex2(b.secondary_color.to_hex().into());
        ui.set_base_hue(hue_of(b.color));
        ui.set_base_speed(b.speed as f32);
        ui.set_base_brightness(b.brightness as f32);
        let pc = self.kbs.get(self.cur).is_some_and(|k| k.pc_available);
        ui.set_storage_enabled(pc);
        ui.set_storage(STORAGES.iter().position(|(s, _)| *s == st.storage).unwrap_or(0) as i32);
        self.refresh_groups();
    }

    fn refresh_groups(&mut self) {
        let Some(st) = self.state.clone() else { return };
        let ui = self.ui();
        let items: Vec<GroupItem> = st
            .custom()
            .iter()
            .map(|g| GroupItem { name: g.name.clone().into(), swatch: to_color(g.color), count: g.keys.len() as i32 })
            .collect();
        ui.set_groups_enabled(self.groups_allowed());
        ui.set_groups(ModelRc::new(VecModel::from(items)));
        let (effects, modes) = self.group_options();
        match self.active.and_then(|i| st.groups.get(i)) {
            Some(g) => {
                ui.set_active_group(self.active.unwrap() as i32 - 1);
                ui.set_group_name(g.name.clone().into());
                ui.set_grp_effect(effects.iter().position(|(e, _)| *e == g.effect).unwrap_or(0) as i32);
                ui.set_grp_mode(modes.iter().position(|(m, _)| *m == g.color_mode).unwrap_or(0) as i32);
                ui.set_grp_color(to_color(g.color));
                ui.set_grp_hex(g.color.to_hex().into());
                ui.set_grp_color2(to_color(g.secondary_color));
                ui.set_grp_hex2(g.secondary_color.to_hex().into());
                ui.set_grp_hue(hue_of(g.color));
                ui.set_grp_speed(g.speed as f32);
                ui.set_grp_brightness(g.brightness as f32);
            }
            None => {
                self.active = None;
                ui.set_active_group(-1);
            }
        }
        self.refresh_rings();
    }

    /// Copies one layer's controls into the state.
    fn read_layer(&mut self, layer: i32) {
        let ui = self.ui();
        let (effects, modes) = if layer == 0 {
            (self.kbs.get(self.cur).map_or(EFFECTS.to_vec(), |k| k.effects.clone()), &MODES[..])
        } else {
            let (e, m) = self.group_options();
            (e.to_vec(), m)
        };
        let idx = if layer == 0 { Some(0) } else { self.active };
        let (Some(st), Some(i)) = (self.state.as_mut(), idx) else { return };
        let Some(g) = st.groups.get_mut(i) else { return };
        let (eff, mode, speed, bright) = if layer == 0 {
            (ui.get_base_effect(), ui.get_base_mode(), ui.get_base_speed(), ui.get_base_brightness())
        } else {
            (ui.get_grp_effect(), ui.get_grp_mode(), ui.get_grp_speed(), ui.get_grp_brightness())
        };
        if let Some(e) = usize::try_from(eff).ok().and_then(|i| effects.get(i)) {
            g.effect = e.0;
        }
        g.color_mode = modes.get(mode.max(0) as usize).map(|m| m.0).unwrap_or_default();
        g.speed = speed.round().clamp(0.0, 100.0) as u8;
        g.brightness = bright.round().clamp(0.0, 100.0) as u8;
        self.dirty = Some(Instant::now());
        if layer == 0 && self.sectors_only() {
            self.refresh_groups(); // sectors come and go with the plain color
        }
    }

    fn set_layer_color(&mut self, layer: i32, which: i32, c: Rgb) {
        let idx = if layer == 0 { Some(0) } else { self.active };
        let (Some(st), Some(i)) = (self.state.as_mut(), idx) else { return };
        let Some(g) = st.groups.get_mut(i) else { return };
        if which == 0 {
            g.color = c;
            if g.color_mode != ColorMode::Single && g.color_mode != ColorMode::Palette {
                g.color_mode = ColorMode::Single; // picking a color means you want to see it
            }
        } else {
            g.secondary_color = c;
        }
        self.dirty = Some(Instant::now());
        self.refresh_all();
    }

    fn toggle_key(&mut self, i: usize) {
        if !self.groups_allowed() {
            return;
        }
        let Some(id) = self.key_ids.get(i).cloned() else { return };
        let Some(gi) = self.active.or_else(|| self.new_group()) else { return };
        let Some(st) = self.state.as_mut() else { return };
        st.toggle_key(gi, &id);
        self.dirty = Some(Instant::now());
        self.refresh_groups();
    }

    fn send_if_due(&mut self) {
        if !self.dirty.is_some_and(|d| d.elapsed() >= SEND_DELAY) {
            return;
        }
        self.dirty = None;
        let (Some(kb), Some(st)) = (self.kbs.get(self.cur), self.state.clone()) else { return };
        let id = kb.id.clone();
        if self.call(json!({ "cmd": "set", "kb": id, "state": st })).is_some() {
            self.refresh_status();
        }
    }

    fn update_preview(&mut self) {
        let Some(kb) = self.kbs.get(self.cur) else { return };
        let id = kb.id.clone();
        let Ok(r) = ipc::request(&json!({ "cmd": "frame", "kb": id })) else {
            self.connected = false;
            return;
        };
        let Some(colors) = r["colors"].as_object() else { return };
        for (i, key) in self.key_ids.iter().enumerate() {
            let (Some(hex), Some(mut item)) = (colors.get(key).and_then(|v| v.as_str()), self.keys.row_data(i)) else { continue };
            let Some(c) = Rgb::from_hex(hex) else { continue };
            let fill = to_color(c);
            if item.fill != fill {
                item.fill = fill;
                item.dark_text = 0.299 * c.r as f32 + 0.587 * c.g as f32 + 0.114 * c.b as f32 > 140.0;
                self.keys.set_row_data(i, item);
            }
        }
    }

    /// Picks up changes made outside this window (console, another window) so an edit
    /// here never writes back an old copy, and tells when the keyboard is still storing.
    fn sync(&mut self) {
        if self.dirty.is_some() || self.last_sync.elapsed() < SYNC_EVERY {
            return;
        }
        self.last_sync = Instant::now();
        let Some(kb) = self.kbs.get(self.cur) else { return };
        let (id, slow) = (kb.id.clone(), !kb.pc_available);
        let Some(busy) = self.call(json!({ "cmd": "busy", "kb": id })) else { return };
        self.ui().set_saving(slow && busy["busy"] == true);
        let Some(r) = self.call(json!({ "cmd": "get", "kb": id })) else { return };
        let Ok(new) = serde_json::from_value::<LightingState>(r["state"].clone()) else { return };
        let old = self.state.as_ref();
        if old.is_some_and(|o| serde_json::to_value(o).ok() == serde_json::to_value(&new).ok()) {
            return;
        }
        let selected = self.active.and_then(|i| old?.groups.get(i)).map(|g| g.id.clone());
        self.active = new
            .groups
            .iter()
            .position(|g| !g.is_base && Some(&g.id) == selected.as_ref())
            .or(if new.groups.len() > 1 { Some(1) } else { None });
        let layout_changed = old.is_none_or(|o| o.layout != new.layout);
        self.state = Some(new);
        if layout_changed {
            self.rebuild_keys();
        }
        self.refresh_all();
        self.refresh_status();
    }

    fn tick(&mut self) {
        if !self.connected {
            if self.last_retry.elapsed() >= Duration::from_secs(2) {
                self.last_retry = Instant::now();
                self.connect();
            }
            return;
        }
        self.send_if_due();
        self.sync();
        self.update_preview();
    }
}

fn build() -> Result<(AppWindow, Rc<RefCell<App>>), slint::PlatformError> {
    let ui = AppWindow::new()?;
    ui.set_effects(strings(EFFECTS.iter().map(|e| e.1.to_string())));
    ui.set_modes(strings(MODES.iter().map(|m| m.1.to_string())));
    ui.set_storages(strings(STORAGES.iter().map(|s| s.1.to_string())));
    ui.set_palette(ModelRc::new(VecModel::from(PALETTE.iter().map(|c| to_color(*c)).collect::<Vec<_>>())));
    let keys = Rc::new(VecModel::<KeyItem>::default());
    ui.set_keys(ModelRc::from(keys.clone()));
    ui.set_preview_w(PREVIEW_W);

    let app = Rc::new(RefCell::new(App {
        ui: ui.as_weak(),
        kbs: vec![],
        cur: 0,
        state: None,
        active: None,
        dirty: None,
        key_ids: vec![],
        keys,
        profiles: vec![],
        connected: false,
        last_retry: Instant::now(),
        last_sync: Instant::now(),
    }));
    app.borrow_mut().connect();

    macro_rules! on {
        ($setter:ident, |$a:ident $(, $p:ident : $t:ty)*| $body:block) => {{
            let app = app.clone();
            ui.$setter(move |$($p: $t),*| { let mut $a = app.borrow_mut(); $body });
        }};
    }

    on!(on_keyboard_selected, |a, i: i32| {
        a.send_if_due();
        a.cur = i.max(0) as usize;
        a.load_keyboard();
    });
    on!(on_layout_selected, |a, i: i32| {
        if let (Some(st), Some(l)) = (a.state.as_mut(), layout::all().get(i.max(0) as usize)) {
            st.layout = l.id.clone();
            a.dirty = Some(Instant::now() - SEND_DELAY);
            a.rebuild_keys();
        }
    });
    on!(on_storage_selected, |a, i: i32| {
        if let (Some(st), Some(s)) = (a.state.as_mut(), STORAGES.get(i.max(0) as usize)) {
            st.storage = s.0;
            a.dirty = Some(Instant::now() - SEND_DELAY);
        }
    });
    on!(on_load_profile, |a, i: i32| {
        if let Some(name) = a.profiles.get(i.max(0) as usize).cloned() {
            if a.call(json!({ "cmd": "load_profile", "name": name })).is_some() {
                a.load_keyboard();
            }
        }
    });
    on!(on_save_profile, |a, i: i32| {
        a.dirty = Some(Instant::now() - SEND_DELAY);
        a.send_if_due();
        if let Some(name) = a.profiles.get(i.max(0) as usize).cloned() {
            if a.call(json!({ "cmd": "save_profile", "name": name.clone() })).is_some() {
                a.ui().set_status(format!("✅ Perfil «{name}» guardado.").into());
            }
        }
    });
    on!(on_key_clicked, |a, i: i32| { a.toggle_key(i.max(0) as usize); });
    on!(on_layer_changed, |a, layer: i32| { a.read_layer(layer); });
    on!(on_layer_color, |a, layer: i32, which: i32, c: Color| { a.set_layer_color(layer, which, from_color(c)); });
    on!(on_layer_hex, |a, layer: i32, which: i32, t: SharedString| {
        match Rgb::from_hex(&t) {
            Some(c) => a.set_layer_color(layer, which, c),
            None => a.ui().set_status(format!("Color inválido: {t} (usa #RRGGBB)").into()),
        }
    });
    on!(on_layer_hue, |a, layer: i32, h: f32| { a.set_layer_color(layer, 0, periphericsrgb::color::hue(h)); });
    on!(on_group_selected, |a, i: i32| {
        a.active = Some(i.max(0) as usize + 1);
        a.refresh_groups();
    });
    on!(on_group_new, |a| {
        if a.new_group().is_some() {
            a.dirty = Some(Instant::now());
            a.refresh_groups();
        }
    });
    on!(on_use_plain_color, |a| {
        if let Some(st) = a.state.as_mut() {
            st.base_mut().effect = Effect::Static;
            st.base_mut().color_mode = ColorMode::Single;
            a.dirty = Some(Instant::now());
            a.refresh_all();
        }
    });
    on!(on_group_delete, |a| {
        let active = a.active;
        if let (Some(st), Some(g)) = (a.state.as_mut(), active) {
            st.delete_group(g);
            a.active = if st.groups.len() > 1 { Some(1) } else { None };
            a.dirty = Some(Instant::now());
            a.refresh_groups();
        }
    });
    on!(on_group_rename, |a, t: SharedString| {
        let active = a.active;
        if let (Some(st), Some(g)) = (a.state.as_mut(), active) {
            if !t.trim().is_empty() {
                st.groups[g].name = t.trim().to_string();
                a.dirty = Some(Instant::now());
                a.refresh_groups();
            }
        }
    });

    Ok((ui, app))
}

fn main() -> Result<(), slint::PlatformError> {
    // On Windows nothing else starts it again if it was closed.
    if cfg!(windows) {
        service::start();
    }
    let (ui, app) = build()?;
    let timer = Timer::default();
    {
        let app = app.clone();
        timer.start(TimerMode::Repeated, Duration::from_millis(66), move || {
            if let Ok(mut a) = app.try_borrow_mut() {
                a.tick();
            }
        });
    }
    ui.run()?;
    // Pending edits are not lost when the window closes
    let mut a = app.borrow_mut();
    a.dirty = a.dirty.map(|_| Instant::now() - SEND_DELAY);
    a.send_if_due();
    Ok(())
}

/// Drives the real window with mouse clicks, off screen, against a simulated keyboard.
#[cfg(test)]
mod tests {
    use super::*;
    use periphericsrgb::drivers::{Driver, Groups};
    use periphericsrgb::engine::Engine;
    use periphericsrgb::model::KeyGroup;
    use slint::platform::software_renderer::{MinimalSoftwareWindow, RepaintBufferType};
    use slint::platform::{Platform, PointerEventButton, WindowAdapter, WindowEvent};
    use slint::{LogicalPosition, PhysicalSize, Rgb8Pixel};
    use std::collections::HashMap;
    use std::io;
    use std::sync::{atomic::AtomicBool, Arc, Mutex};

    const W: u32 = 1100;
    const H: u32 = 900;

    struct Headless(Rc<MinimalSoftwareWindow>, Instant);
    impl Platform for Headless {
        fn create_window_adapter(&self) -> Result<Rc<dyn WindowAdapter>, slint::PlatformError> {
            Ok(self.0.clone())
        }
        fn duration_since_start(&self) -> Duration {
            self.1.elapsed()
        }
    }

    /// A board like the ROYUAN: stores one still picture, slowly.
    struct Flash {
        groups: Groups,
        map: HashMap<String, u16>,
        shown: Arc<Mutex<Vec<Rgb>>>,
    }
    impl Driver for Flash {
        fn name(&self) -> &str { "Simulado" }
        fn node(&self) -> &str { "-" }
        fn vid_pid(&self) -> (u16, u16) { (0xFFFF, if self.groups == Groups::Full { 1 } else { 2 }) }
        fn groups(&self) -> Groups { self.groups }
        fn effects(&self) -> &'static [Effect] {
            if self.groups == Groups::Full { &Effect::ALL } else { &[Effect::Static, Effect::Meteor] }
        }
        fn profile_key(&self) -> &'static str { if self.groups == Groups::Full { "simulado" } else { "sectores" } }
        fn led_map(&self) -> &HashMap<String, u16> { &self.map }
        fn led_count(&self) -> usize { 128 }
        fn per_key_note(&self) -> &'static str { "" }
        fn max_stream_fps(&mut self) -> u32 { 0 }
        fn led_probe_safe(&self) -> bool { false }
        fn apply_native(&mut self, b: &KeyGroup) -> io::Result<()> {
            *self.shown.lock().unwrap() = vec![b.color; 128];
            Ok(())
        }
        fn send_leds(&mut self, l: &[Rgb]) -> io::Result<()> {
            std::thread::sleep(Duration::from_millis(900));
            *self.shown.lock().unwrap() = l.to_vec();
            Ok(())
        }
    }

    struct Rig {
        win: Rc<MinimalSoftwareWindow>,
        app: Rc<RefCell<App>>,
    }
    impl Rig {
        fn run(&self, ms: u64) {
            let end = Instant::now() + Duration::from_millis(ms);
            while Instant::now() < end {
                slint::platform::update_timers_and_animations();
                self.app.borrow_mut().tick();
                std::thread::sleep(Duration::from_millis(15));
            }
        }
        fn click(&self, x: f32, y: f32) {
            let position = LogicalPosition::new(x, y);
            let button = PointerEventButton::Left;
            self.win.dispatch_event(WindowEvent::PointerMoved { position });
            self.win.dispatch_event(WindowEvent::PointerPressed { position, button });
            self.win.dispatch_event(WindowEvent::PointerReleased { position, button });
            self.run(60);
        }
        /// Saves what the window shows when PERIPHERICSRGB_SHOTS names a folder.
        fn shot(&self, name: &str) {
            let mut px = vec![Rgb8Pixel::default(); (W * H) as usize];
            self.win.request_redraw();
            self.win.draw_if_needed(|r| {
                r.render(&mut px, W as usize);
            });
            if let Some(d) = std::env::var_os("PERIPHERICSRGB_SHOTS") {
                let mut out = format!("P6 {W} {H} 255\n").into_bytes();
                out.extend(px.iter().flat_map(|p| [p.r, p.g, p.b]));
                std::fs::write(std::path::Path::new(&d).join(format!("{name}.ppm")), out).unwrap();
            }
        }
    }

    #[test]
    fn make_a_group_with_clicks() {
        let dir = std::env::temp_dir().join(format!("periphericsrgb-gui-test-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        std::env::set_var("XDG_CONFIG_HOME", &dir);
        std::env::set_var("PERIPHERICSRGB_SOCKET", dir.join("s"));
        let shown = Arc::new(Mutex::new(vec![]));
        let shown2 = Arc::new(Mutex::new(vec![]));
        let map = periphericsrgb::drivers::royuan::led_map().clone();
        let engine = Arc::new(Engine::from_drivers(vec![
            Box::new(Flash { groups: Groups::Full, map: map.clone(), shown: shown.clone() }),
            Box::new(Flash { groups: Groups::Static, map: map.clone(), shown: shown2.clone() }),
        ]));
        let e = engine.clone();
        let listener = ipc::bind().unwrap();
        std::thread::spawn(move || ipc::serve(listener, e));
        let e = engine.clone();
        std::thread::spawn(move || {
            static STOP: AtomicBool = AtomicBool::new(false);
            e.run(&STOP)
        });
        std::thread::sleep(Duration::from_millis(300));

        let win = MinimalSoftwareWindow::new(RepaintBufferType::NewBuffer);
        slint::platform::set_platform(Box::new(Headless(win.clone(), Instant::now()))).unwrap();
        let (ui, app) = build().unwrap();
        win.set_size(PhysicalSize::new(W, H));
        ui.show().unwrap();
        let rig = Rig { win, app };
        rig.run(200);
        rig.shot("1-start");
        let led = |k: &str| shown.lock().unwrap()[map[k] as usize];

        // Clicks on the drawn keys. The preview starts at a fixed offset of the window.
        let base = led("KEY_P");
        let (ox, oy) = (26.0, 98.0);
        for k in ["KEY_W", "KEY_A", "KEY_S", "KEY_D", "KEY_UP"] {
            let i = rig.app.borrow().key_ids.iter().position(|x| x == k).unwrap();
            let it = ui.get_keys().row_data(i).unwrap();
            rig.click(ox + it.x + it.w / 2.0, oy + it.y + it.h / 2.0);
        }
        assert_eq!(ui.get_groups().row_count(), 1, "one group from the clicks");
        assert_eq!(ui.get_groups().row_data(0).unwrap().count, 5);
        // The window asks twice a second, and storing takes less than one.
        for _ in 0..60 {
            if ui.get_saving() {
                break;
            }
            rig.run(20);
        }
        assert!(ui.get_saving(), "says that the keyboard is still storing");
        rig.shot("2-group");
        rig.run(2500);
        assert!(!ui.get_saving());
        let color = from_color(ui.get_grp_color());
        for k in ["KEY_W", "KEY_A", "KEY_S", "KEY_D", "KEY_UP"] {
            assert_eq!(led(k), color, "{k}");
        }
        assert_eq!(led("KEY_P"), base);

        // This keyboard cannot animate groups: only what can be seen is offered.
        assert_eq!((ui.get_grp_effects().row_count(), ui.get_effects().row_count()), (2, 24));
        assert!(!ui.get_grp_animated());
        ui.set_grp_mode(3);
        ui.invoke_layer_changed(1);
        assert_eq!(rig.app.borrow().state.as_ref().unwrap().groups[1].color_mode, ColorMode::Palette);
        rig.run(100);
        rig.shot("4-palette");

        // Another color: every key of the group shows it.
        ui.invoke_layer_color(1, 0, Color::from_rgb_u8(255, 0, 0));
        ui.set_grp_mode(0);
        ui.invoke_layer_changed(1);
        rig.run(3000);
        for k in ["KEY_W", "KEY_UP"] {
            assert_eq!(led(k), Rgb::new(255, 0, 0), "{k}");
        }

        // A change from the console shows up here, and an edit here does not undo it.
        let mut st: LightingState =
            serde_json::from_value(ipc::request(&json!({ "cmd": "get", "kb": "simulado" })).unwrap()["state"].clone()).unwrap();
        st.base_mut().color = Rgb::new(0, 0, 255);
        ipc::request(&json!({ "cmd": "set", "kb": "simulado", "state": st })).unwrap();
        rig.run(900);
        assert_eq!(from_color(ui.get_base_color()), Rgb::new(0, 0, 255));
        ui.invoke_layer_color(1, 0, Color::from_rgb_u8(0, 255, 0));
        rig.run(3500);
        assert_eq!((led("KEY_P"), led("KEY_W")), (Rgb::new(0, 0, 255), Rgb::new(0, 255, 0)));
        rig.shot("3-end");

        ui.invoke_group_delete();
        rig.run(1500);
        assert_eq!(led("KEY_W"), Rgb::new(0, 0, 255));

        // A keyboard with color sectors only: a plain color, and other keys in another one.
        ui.set_keyboard(1);
        ui.invoke_keyboard_selected(1);
        rig.run(200);
        assert!(ui.get_sectors_only() && ui.get_groups_enabled());
        let click_key = |k: &str| {
            let i = rig.app.borrow().key_ids.iter().position(|x| x == k).unwrap();
            let it = ui.get_keys().row_data(i).unwrap();
            rig.click(ox + it.x + it.w / 2.0, oy + it.y + it.h / 2.0);
        };
        click_key("KEY_W");
        click_key("KEY_UP");
        assert_eq!(ui.get_group_name(), "Sector 1");
        ui.invoke_layer_color(1, 0, Color::from_rgb_u8(255, 0, 0));
        rig.run(2600);
        let led2 = |k: &str| shown2.lock().unwrap()[map[k] as usize];
        let base = from_color(ui.get_base_color());
        assert_eq!((led2("KEY_W"), led2("KEY_UP"), led2("KEY_P")), (Rgb::new(255, 0, 0), Rgb::new(255, 0, 0), base));
        rig.shot("5-sectors");

        // Another effect moves the whole keyboard: the sector waits and keys cannot be added.
        assert_eq!(ui.get_effects().row_count(), 2, "only its own effects");
        ui.set_base_effect(1);
        ui.invoke_layer_changed(0);
        rig.run(800);
        assert_eq!(rig.app.borrow().state.as_ref().unwrap().base().effect, Effect::Meteor);
        assert!(!ui.get_groups_enabled());
        assert_eq!(led2("KEY_W"), base);
        click_key("KEY_A");
        assert_eq!(ui.get_groups().row_data(0).unwrap().count, 2);
        rig.shot("6-sectors-waiting");
        ui.invoke_use_plain_color();
        rig.run(2000);
        assert!(ui.get_groups_enabled());
        assert_eq!(led2("KEY_W"), Rgb::new(255, 0, 0), "back with the plain color");
        let _ = std::fs::remove_dir_all(&dir);
    }
}
