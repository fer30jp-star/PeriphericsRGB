//! Profiles in ~/.config/periphericsrgb/profiles/<name>.json, same format as the Python app:
//! { "devices": { "royuan": { "groups": {id: group}, "layout": ..., flat fields... } } }

use crate::color::Rgb;
use crate::model::{ColorMode, Effect, KeyGroup, LightingState};
use crate::paths;
use serde_json::{json, Map, Value};
use std::io;

pub fn active_name() -> String {
    std::fs::read_to_string(paths::config_dir().join("state.json"))
        .ok()
        .and_then(|s| serde_json::from_str::<Value>(&s).ok())
        .and_then(|v| v["active_profile"].as_str().map(str::to_string))
        .unwrap_or_else(|| "Gaming".into())
}

pub fn set_active_name(name: &str) -> io::Result<()> {
    std::fs::create_dir_all(paths::config_dir())?;
    std::fs::write(paths::config_dir().join("state.json"), json!({ "active_profile": name }).to_string())
}

pub fn list() -> Vec<String> {
    let mut v: Vec<String> = std::fs::read_dir(paths::profiles_dir())
        .map(|d| {
            d.flatten()
                .filter_map(|e| e.file_name().to_str().and_then(|n| n.strip_suffix(".json")).map(str::to_string))
                .collect()
        })
        .unwrap_or_default();
    v.sort();
    v
}

fn read(name: &str) -> Option<Value> {
    serde_json::from_str(&std::fs::read_to_string(paths::profiles_dir().join(format!("{name}.json"))).ok()?).ok()
}

/// Lighting state of one keyboard from a profile, if the profile has it.
pub fn load_state(name: &str, key: &str, default_layout: &str) -> Option<LightingState> {
    let cfg = read(name)?.get("devices")?.get(key)?.clone();
    // Old profiles stored "full"/"compact" before layout modules existed: a keyboard
    // with its own module (e.g. the K585) keeps it.
    let saved = cfg["layout"].as_str().unwrap_or(default_layout);
    let layout_id = match saved {
        "full" | "compact" if default_layout != "full_104" => default_layout.to_string(),
        other => crate::layout::get(other).id.clone(),
    };
    let mut st = LightingState::new(&layout_id);
    st.stream_enabled = cfg["stream_enabled"].as_bool().unwrap_or(false);
    st.storage = serde_json::from_value(cfg["storage"].clone()).unwrap_or_default();
    let mut has_base = false;
    if let Some(groups) = cfg["groups"].as_object() {
        st.groups.clear();
        for g in groups.values() {
            if let Ok(g) = serde_json::from_value::<KeyGroup>(g.clone()) {
                has_base |= g.is_base;
                st.groups.push(g);
            }
        }
    }
    st.normalize();
    if !has_base {
        // Older profiles: whole-keyboard settings as flat fields
        let b = st.base_mut();
        if let Some(e) = cfg["lighting_mode"].as_str().and_then(Effect::parse) {
            b.effect = e;
        }
        if let Some(c) = cfg["primary_color"].as_str().and_then(Rgb::from_hex) {
            b.color = c;
        }
        if let Some(c) = cfg["secondary_color"].as_str().and_then(Rgb::from_hex) {
            b.secondary_color = c;
        }
        if let Some(m) = cfg["color_mode"].as_str().and_then(ColorMode::parse) {
            b.color_mode = m;
        }
        if let Some(v) = cfg["brightness"].as_u64() {
            b.brightness = v.min(100) as u8;
        }
        if let Some(v) = cfg["speed"].as_u64() {
            b.speed = v.min(100) as u8;
        }
    }
    Some(st)
}

/// Writes the given keyboards into a profile, keeping everything else in the file.
pub fn save_states(name: &str, states: &[(&str, &LightingState)]) -> io::Result<()> {
    let mut doc = read(name).unwrap_or_else(|| json!({ "name": name, "description": "Perfil de PeriphericsRGB", "devices": {} }));
    if !doc["devices"].is_object() {
        doc["devices"] = json!({});
    }
    for (key, st) in states {
        let b = st.base();
        let groups: Map<String, Value> =
            st.groups.iter().map(|g| (g.id.clone(), serde_json::to_value(g).unwrap())).collect();
        let entry = doc["devices"].as_object_mut().unwrap().entry(key.to_string()).or_insert(json!({}));
        if !entry.is_object() {
            *entry = json!({});
        }
        let e = entry.as_object_mut().unwrap();
        e.insert("lighting_mode".into(), serde_json::to_value(b.effect).unwrap());
        e.insert("primary_color".into(), json!(b.color.to_hex()));
        e.insert("secondary_color".into(), json!(b.secondary_color.to_hex()));
        e.insert("color_mode".into(), serde_json::to_value(b.color_mode).unwrap());
        e.insert("brightness".into(), json!(b.brightness));
        e.insert("speed".into(), json!(b.speed));
        e.insert("groups".into(), Value::Object(groups));
        e.insert("layout".into(), json!(st.layout));
        e.insert("stream_enabled".into(), json!(st.stream_enabled));
        e.insert("storage".into(), serde_json::to_value(st.storage).unwrap());
    }
    std::fs::create_dir_all(paths::profiles_dir())?;
    let tmp = paths::profiles_dir().join(format!(".{name}.json.tmp"));
    std::fs::write(&tmp, serde_json::to_string_pretty(&doc)?)?;
    std::fs::rename(tmp, paths::profiles_dir().join(format!("{name}.json")))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn roundtrip_and_legacy() {
        let dir = std::env::temp_dir().join(format!("periphericsrgb-test-{}", std::process::id()));
        std::env::set_var("XDG_CONFIG_HOME", &dir);
        let mut st = LightingState::new("redragon_k585");
        st.base_mut().effect = Effect::ColorWave;
        let g = st.create_group("WASD", Rgb::new(0, 255, 0));
        st.add_key(g, "KEY_Q");
        st.groups[g].effect = Effect::Breathing;
        save_states("T", &[("evision", &st)]).unwrap();
        assert_eq!(load_state("T", "evision", "full_104").unwrap(), st);

        std::fs::write(
            paths::profiles_dir().join("L.json"),
            r##"{"devices":{"royuan":{"lighting_mode":"Breathing","primary_color":"#123456","speed":10,
               "groups":{"g1":{"id":"g1","name":"W","color":"#00FF00","keys":["KEY_W"]}}}}}"##,
        )
        .unwrap();
        let l = load_state("L", "royuan", "full_104").unwrap();
        assert_eq!(l.base().effect, Effect::Breathing);
        assert_eq!(l.base().color, Rgb::new(0x12, 0x34, 0x56));
        assert_eq!(l.groups[1].keys, ["KEY_W"]);
        let _ = std::fs::remove_dir_all(dir);
    }
}
