//! `periphericsrgb` without arguments: a plain menu, for people who do not like commands.

use crate::{call, describe, get_state, map_cmd, set_state};
use periphericsrgb::color::Rgb;
use periphericsrgb::layout;
use periphericsrgb::model::{ColorMode, Effect, KeyGroup, Storage};
use serde_json::Value;
use serde_json::json;
use std::io::{self, Write};

const COLORS: [(&str, Rgb); 10] = [
    ("rojo", Rgb::new(255, 0, 0)), ("verde", Rgb::new(0, 255, 0)), ("azul", Rgb::new(0, 0, 255)),
    ("blanco", Rgb::WHITE), ("amarillo", Rgb::new(255, 200, 0)), ("naranja", Rgb::new(255, 90, 0)),
    ("morado", Rgb::new(150, 0, 255)), ("rosa", Rgb::new(255, 0, 110)), ("cian", Rgb::new(0, 255, 255)),
    ("negro", Rgb::BLACK),
];

/// None = the input is over.
fn ask(q: &str) -> Option<String> {
    print!("{q} ");
    io::stdout().flush().ok();
    let mut s = String::new();
    (io::stdin().read_line(&mut s).unwrap_or(0) > 0).then(|| s.trim().to_string())
}

pub fn parse_color(s: &str) -> Option<Rgb> {
    let s = s.trim().to_lowercase();
    COLORS.iter().find(|(n, _)| *n == s).map(|c| c.1).or_else(|| Rgb::from_hex(&s))
}

fn name(e: Effect) -> String {
    serde_json::to_value(e).unwrap().as_str().unwrap_or("").to_string()
}

fn ask_color() -> Option<Rgb> {
    let names: Vec<&str> = COLORS.iter().map(|c| c.0).collect();
    let c = ask(&format!("Color ({}, o código como FF8800):", names.join(", ")))?;
    let r = parse_color(&c);
    if r.is_none() && !c.is_empty() {
        println!("No conozco ese color.");
    }
    r
}

fn ask_percent(what: &str, now: u8) -> Option<u8> {
    let v = ask(&format!("{what} de 0 a 100 (ahora {now}):"))?;
    let r = v.trim_end_matches('%').trim().parse::<u8>().ok().filter(|n| *n <= 100);
    if r.is_none() && !v.is_empty() {
        println!("Escribe un número de 0 a 100.");
    }
    r
}

fn ask_effect(kb: &str) -> Option<Effect> {
    let all = serde_json::from_value(info(kb)["info"]["caps"]["effects"].clone()).unwrap_or_else(|_| Effect::ALL.to_vec());
    for (i, e) in all.iter().enumerate() {
        print!("{:>3}. {:<18}{}", i + 1, name(*e), if i % 3 == 2 { "\n" } else { "" });
    }
    let v = ask("\nNúmero o nombre del efecto:")?;
    let r = v.parse::<usize>().ok().and_then(|n| all.get(n.checked_sub(1)?).copied()).or_else(|| Effect::parse(&v));
    if r.is_none() && !v.is_empty() {
        println!("No conozco ese efecto.");
    }
    r
}

fn choose_keyboard() -> Option<String> {
    let r = call(json!({ "cmd": "list" }));
    let list = r["keyboards"].as_array().cloned().unwrap_or_default();
    let id = |i: usize| list.get(i).and_then(|k| k["info"]["id"].as_str()).map(str::to_string);
    match list.len() {
        0 => {
            println!("No encontré ningún teclado compatible (USB 320f o 3151).");
            println!("Conéctalo por cable y elige R para buscar otra vez.");
            None
        }
        1 => id(0),
        _ => {
            println!();
            for (i, k) in list.iter().enumerate() {
                println!("  {}. {}", i + 1, k["info"]["name"].as_str().unwrap_or(""));
            }
            id(ask("¿Cuál teclado?")?.parse::<usize>().ok()?.checked_sub(1)?)
        }
    }
}

fn info(kb: &str) -> Value {
    let r = call(json!({ "cmd": "list" }));
    r["keyboards"].as_array().and_then(|v| v.iter().find(|k| k["info"]["id"] == kb)).cloned().unwrap_or_default()
}

fn ask_storage(kb: &str) {
    let k = info(kb);
    let pc = k["pc_available"] == true;
    println!("\n¿Dónde quieres que corra la iluminación?");
    println!("  1 Automático   (recomendado: el programa elige lo mejor para este teclado)");
    println!("  2 En el teclado: se queda guardado aunque cierres PeriphericsRGB o lo uses en otra PC.");
    println!("                   Las animaciones de los grupos de teclas se ven fijas.");
    if pc {
        println!("  3 En la PC (RAM): todo animado, pero necesita PeriphericsRGB abierto.");
        println!("                   Al cerrarlo se guarda en el teclado una versión fija.");
    } else {
        println!("  (En la PC no se puede: este teclado guarda todo en su memoria.)");
    }
    let Some(v) = ask(">") else { return };
    let choice = match v.as_str() {
        "1" => Storage::Auto,
        "2" => Storage::Keyboard,
        "3" if pc => Storage::Pc,
        other => match Storage::parse(other) {
            Some(Storage::Pc) if !pc => return println!("Este teclado no puede correr en la PC."),
            Some(s) => s,
            None => return,
        },
    };
    edit_state(kb, |st| st.storage = choice);
    println!("{}", info(kb)["runs_on_note"].as_str().unwrap_or(""));
}

fn edit_state(kb: &str, change: impl FnOnce(&mut periphericsrgb::model::LightingState)) {
    let (_, mut st) = get_state(kb);
    change(&mut st);
    set_state(kb, &st);
}

fn edit(kb: &str, change: impl FnOnce(&mut KeyGroup)) {
    let (_, mut st) = get_state(kb);
    change(st.base_mut());
    set_state(kb, &st);
}

pub fn run() {
    let mut kb = choose_keyboard();
    loop {
        println!("\n=== PeriphericsRGB ===");
        if let Some(k) = &kb {
            let (id, st) = get_state(k);
            println!("{id}:  {}", describe(st.base()));
            let k_info = info(&id);
            let sectors = k_info["info"]["caps"]["groups"] == "static";
            let groups = !sectors || st.base().is_plain_color();
            for g in st.custom().iter().filter(|g| groups && !g.keys.is_empty()) {
                let keys: Vec<String> = g.keys.iter().map(|k| layout::label(k)).collect();
                println!("  grupo {}  [{}]", describe(g), keys.join(" "));
            }
            let place = if k_info["runs_on"] == "pc" { "EN LA PC (RAM)" } else { "EN EL TECLADO" };
            println!("  ▶ Corre {place} · preferencia: {}", st.storage.label());
            println!("    {}", k_info["runs_on_note"].as_str().unwrap_or(""));
            println!("  1 Efecto     2 Color      3 Velocidad   4 Brillo");
            println!("  5 Colorear unas teclas    6 Quitar un grupo de teclas");
            if sectors && !groups {
                println!("    (en este teclado, colorear teclas deja todo el teclado en color fijo)");
            }
            println!("  7 Mapear teclas (si se enciende la que no es)   8 Deshacer el mapeo");
            println!("  A Dónde corre: en el teclado o en la PC");
        }
        println!("  9 Cambiar de teclado      R Buscar teclados     0 Salir");
        let Some(op) = ask(">") else { return };
        let op = op.to_lowercase();
        match (op.as_str(), kb.clone()) {
            ("0" | "salir", _) => return,
            ("9", _) => kb = choose_keyboard().or(kb),
            ("r", _) => {
                crate::restart_daemon();
                kb = choose_keyboard();
            }
            ("1", Some(k)) => {
                if let Some(e) = ask_effect(&k) {
                    edit(&k, |g| g.effect = e);
                }
            }
            ("2", Some(k)) => {
                if let Some(c) = ask_color() {
                    edit(&k, |g| {
                        g.color = c;
                        g.color_mode = ColorMode::Single;
                    });
                }
            }
            ("3", Some(k)) => {
                let now = get_state(&k).1.base().speed;
                if let Some(v) = ask_percent("Velocidad", now) {
                    edit(&k, |g| g.speed = v);
                }
            }
            ("4", Some(k)) => {
                let now = get_state(&k).1.base().brightness;
                if let Some(v) = ask_percent("Brillo", now) {
                    edit(&k, |g| g.brightness = v);
                }
            }
            ("5", Some(k)) => {
                let keys = layout::parse_keys(&ask("Teclas (ej. wasd, o f1 f2 espacio):").unwrap_or_default());
                if keys.is_empty() {
                    continue;
                }
                let Some(c) = ask_color() else { continue };
                let (_, mut st) = get_state(&k);
                let n = st.custom().len() + 1;
                if info(&k)["info"]["caps"]["groups"] == "static" {
                    st.base_mut().effect = Effect::Static;
                    st.base_mut().color_mode = ColorMode::Single;
                }
                let i = st.create_group(&format!("Teclas {n}"), c);
                for key in &keys {
                    st.add_key(i, key);
                }
                set_state(&k, &st);
            }
            ("6", Some(k)) => {
                let (_, mut st) = get_state(&k);
                for (i, g) in st.custom().iter().enumerate() {
                    println!("  {}. {}", i + 1, describe(g));
                }
                let pick = ask("¿Cuál quito? (Enter = ninguno)").and_then(|v| v.parse::<usize>().ok());
                // Index 0 is the whole keyboard.
                if let Some(i) = pick.filter(|i| (1..st.groups.len()).contains(i)) {
                    st.delete_group(i);
                    set_state(&k, &st);
                }
            }
            ("7", Some(k)) => {
                println!("\n¿Qué tan rápido vas a pulsar? Es el tiempo que espero antes de pasar a lo siguiente.");
                println!("  1 Con calma (8 s)   2 Normal (4 s)   3 Rápido (2 s)   o escribe los segundos");
                let Some(v) = ask("Enter = normal:") else { return };
                let Some(wait) = map_cmd::speed_choice(&v) else {
                    println!("No entendí la velocidad.");
                    continue;
                };
                map_cmd::run(&["map".into(), k, "--speed".into(), format!("{}", wait.as_secs_f32())]);
            }
            ("a", Some(k)) => ask_storage(&k),
            ("8", Some(k)) => map_cmd::run(&["map".into(), k, "--reset".into()]),
            _ => {}
        }
    }
}
