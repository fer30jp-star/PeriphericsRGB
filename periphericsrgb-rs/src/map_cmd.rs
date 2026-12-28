//! `periphericsrgb map`: the mapping assistant on screen.

use crate::{call, die, get_state, opt};
use periphericsrgb::color::Rgb;
use periphericsrgb::keys::{QuietTerminal, Watcher};
use periphericsrgb::mapper::{self, Host, Map};
use periphericsrgb::layout::Layout;
use periphericsrgb::{drivers, ipc, layout};
use std::collections::HashSet;
use serde_json::{json, Value};
use std::io::{self, Write};
use std::time::{Duration, Instant};

pub const SPEEDS: &str = "lenta, normal, rapida, o los segundos de espera (ej. 2.5)";

pub fn parse_speed(s: &str) -> Option<Duration> {
    let secs = match s.trim().to_lowercase().as_str() {
        "lenta" | "lento" => 8.0,
        "" | "normal" => 4.0,
        "rapida" | "rápida" | "rapido" | "rápido" => 2.0,
        n => n.trim_end_matches('s').replace(',', ".").parse::<f32>().ok().filter(|v| (0.5..=60.0).contains(v))?,
    };
    Some(Duration::from_secs_f32(secs))
}

fn ask(req: Value) -> Result<Value, String> {
    let r = ipc::request(&req).map_err(|e| format!("se perdió la conexión con periphericsrgbd: {e}"))?;
    if r["ok"] == true { Ok(r) } else { Err(r["error"].as_str().unwrap_or("error desconocido").into()) }
}

fn find(id: &str) -> Result<Value, String> {
    let list = ask(json!({ "cmd": "list" }))?;
    list["keyboards"].as_array().and_then(|v| v.iter().find(|k| k["info"]["id"] == id)).cloned()
        .ok_or_else(|| "el teclado ya no aparece".into())
}

/// Shows frames through the daemon.
struct Lights {
    id: String,
    live: bool,
}

impl Host for Lights {
    fn show(&mut self, leds: &[Rgb]) -> Result<(), String> {
        let leds: Vec<String> = leds.iter().map(|c| c.to_hex()).collect();
        ask(json!({ "cmd": "paint", "kb": self.id, "leds": leds }))?;
        let limit = Instant::now() + Duration::from_secs(45);
        while ask(json!({ "cmd": "busy", "kb": self.id }))?["busy"] == true {
            if Instant::now() > limit {
                return Err("el teclado no responde; desconéctalo y vuelve a conectarlo".into());
            }
            std::thread::sleep(Duration::from_millis(20));
        }
        if self.live {
            std::thread::sleep(Duration::from_millis(60));
        }
        match find(&self.id)?["error"].as_str() {
            Some(e) => Err(format!("el teclado dio error: {e}")),
            None => Ok(()),
        }
    }
    fn say(&mut self, msg: &str) {
        println!("{msg}");
    }
    fn pressed(&mut self, key: &str) {
        print!(" {}", layout::label(key));
        io::stdout().flush().ok();
    }
}

/// The three speeds, for menus: number -> seconds of waiting.
pub fn speed_choice(s: &str) -> Option<Duration> {
    match s.trim() {
        "1" => parse_speed("lenta"),
        "2" | "" => parse_speed("normal"),
        "3" => parse_speed("rapida"),
        other => parse_speed(other),
    }
}

fn yes(q: &str) -> bool {
    print!("{q} (s/N) ");
    io::stdout().flush().ok();
    let mut l = String::new();
    io::stdin().read_line(&mut l).unwrap_or(0) > 0 && matches!(l.trim().to_lowercase().as_str(), "s" | "si" | "sí" | "y")
}

fn enter(q: &str) -> bool {
    print!("{q}");
    io::stdout().flush().ok();
    let mut l = String::new();
    io::stdin().read_line(&mut l).unwrap_or(0) > 0
}

/// The keyboard drawn with each key colored: mapped, doubtful, or not mapped.
pub fn draw(l: &Layout, mapped: &HashSet<String>, doubtful: &HashSet<String>) {
    const SCALE: f32 = 4.0;
    for row in 0..l.rows {
        let mut keys: Vec<_> = l.keys.iter().filter(|k| k.row == row).collect();
        keys.sort_by(|a, b| a.x.total_cmp(&b.x));
        let mut line = String::new();
        let mut col = 0usize;
        for k in keys {
            let at = (k.x * SCALE).round() as usize;
            let width = ((k.w * SCALE).round() as usize).max(3) - 1;
            if at > col {
                line.push_str(&" ".repeat(at - col));
                col = at;
            }
            let text: String = k.label.chars().take(width).collect();
            let pad = width - text.chars().count();
            let cell = format!("{text}{}", " ".repeat(pad));
            let style = if doubtful.contains(&k.id) {
                "\x1b[30;43m"
            } else if mapped.contains(&k.id) {
                "\x1b[30;42m"
            } else {
                "\x1b[37;100m"
            };
            line.push_str(&format!("{style}{cell}\x1b[0m "));
            col += width + 1;
        }
        println!("  {line}");
    }
    println!("  \x1b[30;42m mapeada \x1b[0m  \x1b[30;43m dudosa \x1b[0m  \x1b[37;100m sin mapear (usa la de fábrica) \x1b[0m");
}

fn intro(name: &str, colors: bool, rounds: usize, wait: Duration) -> bool {
    println!("\n══════ MAPEADOR · {name} ══════");
    println!("Sirve para que, al colorear una tecla, se encienda ESA tecla y no otra.\n");
    if colors {
        println!("Cómo funciona ({rounds} rondas, unos minutos):");
        println!("  1. El teclado se pinta de rojo, verde y azul mezclados.");
        println!("  2. Te pido un color: pulsa, una por una, TODAS las teclas de ese color.");
        println!("     Las apagadas no se pulsan. El orden da igual; repetir una tampoco importa.");
        println!("  3. Cuando acabes con ese color, no toques nada {} s y paso al siguiente.", wait.as_secs_f32());
        println!("  Este teclado guarda cada imagen en su memoria: entre rondas tarda unos segundos.");
    } else {
        println!("Cómo funciona:");
        println!("  1. Se enciende UNA luz blanca.");
        println!("  2. Pulsa la tecla donde está esa luz. Pasa sola a la siguiente.");
        println!("  3. Si no ves ninguna luz, no toques nada: en {} s sigue.", wait.as_secs_f32());
    }
    println!("\nConsejos: deja esta ventana al frente (las teclas también llegan al programa de delante).");
    println!("Ctrl+C cancela. No se guarda nada hasta el final; lo que ya estaba mapeado se conserva.\n");
    enter("Enter para empezar… ")
}

fn test_live(lights: &mut Lights, vid: u16, pid: u16, map: &Map, slots: usize) {
    if !yes("\n¿Probar? Pulsas teclas y se enciende su luz para que lo compruebes.") {
        return;
    }
    let Ok(mut keys) = Watcher::open(vid, pid) else { return };
    println!("Pulsa teclas. Para terminar: no toques nada 6 s, o Ctrl+C.");
    let quiet = QuietTerminal::new();
    loop {
        match periphericsrgb::keys::Presses::wait(&mut keys, Duration::from_secs(6)) {
            periphericsrgb::keys::Event::Key(k) => {
                let mut leds = vec![Rgb::BLACK; slots];
                match map.get(&k) {
                    Some(&i) if (i as usize) < slots => {
                        leds[i as usize] = Rgb::new(0, 255, 0);
                        print!(" {}✓", layout::label(&k));
                    }
                    _ => print!(" {}(fábrica)", layout::label(&k)),
                }
                io::stdout().flush().ok();
                if lights.show(&leds).is_err() {
                    break;
                }
            }
            _ => break,
        }
    }
    drop(quiet);
    println!("\nSi alguna encendió otra luz, vuelve a mapear: lo nuevo reemplaza a lo viejo.");
}

pub fn run(args: &[String]) {
    let kb = args.get(1).filter(|a| !a.starts_with("--")).map(String::as_str).unwrap_or("");
    let (id, st) = get_state(kb);
    let k = find(&id).unwrap_or_else(|e| die(e));
    let (vid, pid) = (k["info"]["vid"].as_u64().unwrap_or(0) as u16, k["info"]["pid"].as_u64().unwrap_or(0) as u16);
    let name = k["info"]["name"].as_str().unwrap_or("").to_string();

    if args.iter().any(|a| a == "--reset") {
        if let Err(e) = drivers::delete_calibration(vid, pid, &st.layout) {
            die(e);
        }
        call(json!({ "cmd": "reload_calibration", "kb": id }));
        println!("Mapa borrado: {name} vuelve al de fábrica.");
        return;
    }

    let slots = k["led_slots"].as_u64().unwrap_or(126) as usize;
    let live = k["info"]["caps"]["always_streams"] == true;
    let wait = speed_choice(opt(args, "--speed").unwrap_or("normal")).unwrap_or_else(|| die(format!("velocidad: {SPEEDS}")));
    let colors = match opt(args, "--metodo") {
        None => !live,
        Some("luz") if !live => die("en este teclado cada cambio de luz se graba en su memoria: solo se puede con --metodo colores"),
        Some("luz") => false,
        Some("colores") => true,
        Some(_) => die("--metodo luz | colores"),
    };
    let num = |n: &str, d: usize| opt(args, n).map(|v| v.parse().unwrap_or_else(|_| die(format!("{n}: número de luz")))).unwrap_or(d);
    let (start, end) = (num("--start", 0), num("--end", slots - 1).min(slots - 1));
    if start > end {
        die(format!("--start y --end van de 0 a {}", slots - 1));
    }
    let lay = layout::get(&st.layout);
    let old = drivers::load_calibration(vid, pid, &st.layout);
    if !old.is_empty() {
        println!("\nYa hay {} teclas mapeadas en este teclado:", old.len());
        draw(&lay, &old.keys().cloned().collect(), &HashSet::new());
    }
    if !intro(&name, colors, mapper::digits(0, slots).len(), wait) {
        return;
    }

    let mut lights = Lights { id: id.clone(), live };
    let mut found = Map::new();
    let mut doubtful: Vec<String> = Vec::new();
    let mut todo: Vec<usize> = (start..=end).collect();
    let finish = |msg: &str| {
        let _ = ask(json!({ "cmd": "reload_calibration", "kb": id }));
        let _ = ask(json!({ "cmd": "probe_end", "kb": id }));
        println!("\n{msg}");
    };
    loop {
        std::thread::sleep(Duration::from_millis(400));
        let mut keys = Watcher::open(vid, pid).unwrap_or_else(|e| die(format!("no se pueden leer las teclas: {e}")));
        let quiet = QuietTerminal::new();
        let result: Result<Option<(Map, Vec<String>)>, String> = if colors {
            mapper::by_colors(&mut lights, &mut keys, slots, wait)
        } else {
            mapper::one_by_one(&mut lights, &mut keys, &todo, slots, wait).map(|m| m.map(|m| (m, Vec::new())))
        };
        drop(quiet);
        drop(keys);
        let (map, bad) = match result {
            Err(e) => return finish(&format!("Error: {e}. No se guardó nada.")),
            Ok(None) if found.is_empty() => return finish("Cancelado. No se guardó nada."),
            Ok(None) => break, // keep what earlier passes found
            Ok(Some(r)) => r,
        };
        found = mapper::merge(&found, &map);
        // A key that a later pass placed is no longer in doubt.
        doubtful.retain(|k| !found.contains_key(k));
        doubtful.extend(bad.into_iter().filter(|k| !found.contains_key(k)));
        doubtful.sort();
        doubtful.dedup();

        let shown: HashSet<String> = old.keys().chain(found.keys()).cloned().collect();
        println!("\nResultado hasta ahora ({} teclas nuevas):", found.len());
        draw(&lay, &shown, &doubtful.iter().cloned().collect());
        if colors {
            if doubtful.is_empty() {
                break;
            }
            let names: Vec<String> = doubtful.iter().map(|k| layout::label(k)).collect();
            println!("\nDudosas (faltó pulsarlas o fue en otro color): {}", names.join(", "));
            if !yes("¿Otra pasada para arreglarlas? En ella pulsa SOLO esas teclas.") {
                break;
            }
        } else {
            let used: HashSet<u16> = found.values().copied().collect();
            todo.retain(|i| !used.contains(&(*i as u16)));
            if todo.is_empty() || !yes(&format!(
                "\nQuedaron {} luces sin tecla (algunas no existen en tu teclado). ¿Repetir solo esas?",
                todo.len()
            )) {
                break;
            }
        }
        if !enter("Enter para empezar… ") {
            break;
        }
    }
    if found.is_empty() {
        return finish("No se reconoció ninguna tecla. No se guardó nada.");
    }
    let all = mapper::merge(&old, &found);
    match drivers::save_calibration(vid, pid, &st.layout, &all) {
        Ok(p) => {
            let _ = ask(json!({ "cmd": "reload_calibration", "kb": id }));
            println!("\n✅ Guardadas {} teclas ({} en total) en {}", found.len(), all.len(), p.display());
            if live {
                test_live(&mut lights, vid, pid, &all, slots);
            }
            finish("Listo. Tus colores vuelven a como estaban.");
        }
        Err(e) => finish(&format!("No se pudo guardar: {e}")),
    }
}
