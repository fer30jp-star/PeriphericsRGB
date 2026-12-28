//! Keyboard layout modules: physical keys, geometry and LED indices.
//!
//! Built-in modules are compiled in; JSON files in ~/.config/periphericsrgb/layouts/
//! add new ones or override a built-in with the same id (same format as before).

use crate::paths;
use serde::Deserialize;
use std::collections::HashMap;
use std::sync::{Arc, OnceLock, RwLock};

const BUILTIN: [&str; 3] = [
    include_str!("../layouts/full_104.json"),
    include_str!("../layouts/compact_60.json"),
    include_str!("../layouts/redragon_k585.json"),
];

#[derive(Clone, Debug)]
pub struct KeyDef {
    pub id: String,
    pub label: String,
    pub zone: String,
    /// Left edge and width in key units; row index.
    pub x: f32,
    pub w: f32,
    pub row: usize,
}

#[derive(Clone, Debug)]
pub struct KeyGeom {
    pub id: String,
    /// Key center normalized to 0..1 on both axes.
    pub x: f32,
    pub y: f32,
    pub row: usize,
    pub zone: String,
}

#[derive(Clone, Debug)]
pub struct Layout {
    pub id: String,
    pub name: String,
    pub description: String,
    pub keys: Vec<KeyDef>,
    pub rows: usize,
    pub width: f32,
    pub leds: HashMap<String, u16>,
    pub led_count: usize,
    pub leds_exclusive: bool,
    pub devices: Vec<(u16, u16)>,
    pub geometry: Vec<KeyGeom>,
}

impl Layout {
    pub fn key_ids(&self) -> impl Iterator<Item = &str> {
        self.keys.iter().map(|k| k.id.as_str())
    }

    pub fn has_key(&self, id: &str) -> bool {
        self.keys.iter().any(|k| k.id == id)
    }
}

#[derive(Deserialize)]
#[serde(untagged)]
enum Item {
    Id(String),
    Gap { gap: f32 },
    Key { id: String, label: Option<String>, w: Option<f32>, zone: Option<String> },
}

#[derive(Deserialize)]
struct DeviceId {
    vid: String,
    pid: String,
}

#[derive(Deserialize)]
struct LayoutFile {
    id: String,
    name: Option<String>,
    #[serde(default)]
    description: String,
    rows: Vec<Vec<Item>>,
    #[serde(default)]
    leds: HashMap<String, Option<u16>>,
    #[serde(default)]
    led_count: usize,
    #[serde(default)]
    leds_exclusive: bool,
    #[serde(default)]
    devices: Vec<DeviceId>,
}

fn parse_hex(s: &str) -> Option<u16> {
    u16::from_str_radix(s.trim_start_matches("0x").trim_start_matches("0X"), 16).ok()
}

/// Parses one layout module. `standard` supplies labels/widths/zones for bare key ids.
pub fn parse(json: &str, standard: &HashMap<String, KeyDef>) -> Result<Layout, String> {
    let f: LayoutFile = serde_json::from_str(json).map_err(|e| e.to_string())?;
    let mut keys = Vec::new();
    let mut width: f32 = 1.0;
    for (r, row) in f.rows.iter().enumerate() {
        let mut x = 0.0;
        for item in row {
            match item {
                Item::Gap { gap } => x += gap,
                Item::Id(id) | Item::Key { id, .. } => {
                    let id = id.to_uppercase();
                    let std = standard.get(&id);
                    let (label, w, zone) = match item {
                        Item::Key { label, w, zone, .. } => (label.clone(), *w, zone.clone()),
                        _ => (None, None, None),
                    };
                    let w = w.or(std.map(|s| s.w)).unwrap_or(1.0);
                    keys.push(KeyDef {
                        label: label
                            .or(std.map(|s| s.label.clone()))
                            .unwrap_or_else(|| id.trim_start_matches("KEY_").to_string()),
                        zone: zone.or(std.map(|s| s.zone.clone())).unwrap_or_else(|| "modifiers".into()),
                        id,
                        x,
                        w,
                        row: r,
                    });
                    x += w;
                }
            }
        }
        width = width.max(x);
    }
    let rows = f.rows.len().max(1);
    let geometry = keys
        .iter()
        .map(|k| KeyGeom {
            id: k.id.clone(),
            x: (k.x + k.w / 2.0) / width,
            y: (k.row as f32 + 0.5) / rows as f32,
            row: k.row,
            zone: k.zone.clone(),
        })
        .collect();
    Ok(Layout {
        name: f.name.unwrap_or_else(|| f.id.clone()),
        id: f.id,
        description: f.description,
        keys,
        rows,
        width,
        leds: f.leds.into_iter().filter_map(|(k, v)| v.map(|v| (k.to_uppercase(), v))).collect(),
        led_count: f.led_count,
        leds_exclusive: f.leds_exclusive,
        devices: f.devices.iter().filter_map(|d| Some((parse_hex(&d.vid)?, parse_hex(&d.pid)?))).collect(),
        geometry,
    })
}

pub struct Registry {
    layouts: Vec<Arc<Layout>>,
    standard: HashMap<String, KeyDef>,
}

fn registry() -> &'static RwLock<Registry> {
    static REG: OnceLock<RwLock<Registry>> = OnceLock::new();
    REG.get_or_init(|| RwLock::new(Registry::load()))
}

impl Registry {
    fn load() -> Registry {
        let empty = HashMap::new();
        let full = parse(BUILTIN[0], &empty).expect("built-in full_104");
        let standard: HashMap<String, KeyDef> = full.keys.iter().map(|k| (k.id.clone(), k.clone())).collect();
        let mut layouts: Vec<Arc<Layout>> = vec![Arc::new(full)];
        for json in &BUILTIN[1..] {
            layouts.push(Arc::new(parse(json, &standard).expect("built-in layout")));
        }
        if let Ok(dir) = std::fs::read_dir(paths::layouts_dir()) {
            let mut files: Vec<_> = dir.flatten().map(|e| e.path()).collect();
            files.sort();
            for path in files.into_iter().filter(|p| p.extension().is_some_and(|e| e == "json")) {
                match std::fs::read_to_string(&path).map_err(|e| e.to_string()).and_then(|j| parse(&j, &standard)) {
                    Ok(l) => {
                        layouts.retain(|x| x.id != l.id);
                        layouts.push(Arc::new(l));
                    }
                    Err(e) => eprintln!("[periphericsrgb] layout inválido {}: {e}", path.display()),
                }
            }
        }
        Registry { layouts, standard }
    }
}

pub fn reload() {
    *registry().write().unwrap() = Registry::load();
}

pub fn all() -> Vec<Arc<Layout>> {
    registry().read().unwrap().layouts.clone()
}

/// Layout by id ("full"/"compact" from old profiles accepted); falls back to full_104.
pub fn get(id: &str) -> Arc<Layout> {
    let id = match id {
        "full" => "full_104",
        "compact" => "compact_60",
        other => other,
    };
    let reg = registry().read().unwrap();
    reg.layouts.iter().find(|l| l.id == id).unwrap_or(&reg.layouts[0]).clone()
}

pub fn default_for(vid: u16, pid: u16) -> Option<String> {
    all().into_iter().find(|l| l.devices.contains(&(vid, pid))).map(|l| l.id.clone())
}

/// Human label for a key id, from any known layout.
pub fn label(id: &str) -> String {
    let reg = registry().read().unwrap();
    if let Some(k) = reg.standard.get(id) {
        return k.label.clone();
    }
    reg.layouts
        .iter()
        .flat_map(|l| l.keys.iter())
        .find(|k| k.id == id)
        .map(|k| k.label.clone())
        .unwrap_or_else(|| id.trim_start_matches("KEY_").to_string())
}

/// The key exists in some layout module.
pub fn is_known(id: &str) -> bool {
    let reg = registry().read().unwrap();
    reg.standard.contains_key(id) || reg.layouts.iter().any(|l| l.has_key(id))
}

/// "w", "space", "f1", "g3", "KEY_W" -> "KEY_W". Unknown names give KEY_<NAME>.
pub fn normalize_key(s: &str) -> Option<String> {
    let s = s.trim();
    if s.is_empty() {
        return None;
    }
    let up = s.to_uppercase();
    let syn: &[(&str, &str)] = &[
        ("ESPACIO", "SPACE"), ("INTRO", "ENTER"), ("RETURN", "ENTER"), ("ESCAPE", "ESC"),
        ("BLOQMAYUS", "CAPS"), ("SHIFT", "LSHIFT"), ("CTRL", "LCTRL"), ("CONTROL", "LCTRL"),
        ("ALT", "LALT"), ("ALTGR", "RALT"), ("WIN", "LWIN"), ("BORRAR", "BACKSPACE"),
        ("ARRIBA", "UP"), ("ABAJO", "DOWN"), ("IZQUIERDA", "LEFT"), ("DERECHA", "RIGHT"),
        ("SUPR", "DEL"), ("DELETE", "DEL"), ("INSERT", "INS"), ("INICIO", "HOME"), ("FIN", "END"),
        ("`", "GRAVE"), ("~", "GRAVE"), ("-", "MINUS"), ("=", "EQUAL"), ("[", "LBRACKET"),
        ("]", "RBRACKET"), ("\\", "BACKSLASH"), (";", "SEMICOLON"), ("'", "QUOTE"),
        (",", "COMMA"), (".", "DOT"), ("/", "SLASH"),
    ];
    let name = syn.iter().find(|(a, _)| *a == up).map(|(_, b)| b.to_string()).unwrap_or(up);
    let name = name.trim_start_matches("KEY_").to_string();
    if !name.chars().all(|c| c.is_ascii_alphanumeric() || c == '_') {
        return None;
    }
    Some(format!("KEY_{name}"))
}

/// Keys typed as text: "wasd", "w a s d", "w,a,s,d", "space f1".
pub fn parse_keys(text: &str) -> Vec<String> {
    let text = text.trim();
    let tokens: Vec<String> = if text.contains([' ', ',']) {
        text.split([' ', ',']).filter(|t| !t.is_empty()).map(str::to_string).collect()
    } else if text.chars().count() > 1 && normalize_key(text).is_some_and(|k| is_known(&k)) {
        vec![text.to_string()]
    } else {
        text.chars().map(|c| c.to_string()).collect()
    };
    let mut out: Vec<String> = Vec::new();
    for t in tokens {
        if let Some(k) = normalize_key(&t) {
            if !out.contains(&k) {
                out.push(k);
            }
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn builtins() {
        assert_eq!(get("full_104").keys.len(), 104);
        assert_eq!(get("compact").keys.len(), 61);
        let k = get("redragon_k585");
        assert_eq!(k.keys.len(), 42);
        assert!(k.leds_exclusive);
        assert_eq!(k.led_count, 86);
        assert_eq!(k.leds["KEY_Q"], 10);
        assert_eq!(default_for(0x320F, 0x5000).as_deref(), Some("redragon_k585"));
        assert!(get("nope").id == "full_104");
    }

    #[test]
    fn geometry_is_normalized() {
        for l in all() {
            assert!(l.geometry.iter().all(|g| (0.0..=1.0).contains(&g.x) && (0.0..=1.0).contains(&g.y)));
        }
    }

    #[test]
    fn typed_keys() {
        assert_eq!(parse_keys("asdw"), ["KEY_A", "KEY_S", "KEY_D", "KEY_W"]);
        assert_eq!(parse_keys("w, a"), ["KEY_W", "KEY_A"]);
        assert_eq!(parse_keys("space"), ["KEY_SPACE"]);
        assert_eq!(parse_keys("f1"), ["KEY_F1"]);
        assert_eq!(normalize_key("g3").as_deref(), Some("KEY_G3"));
        assert_eq!(label("KEY_SPACE"), "Espacio");
    }
}
