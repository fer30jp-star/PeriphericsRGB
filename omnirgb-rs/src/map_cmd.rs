//! `omnirgb map`: the mapping assistant on screen.

use crate::{call, die, get_state, opt};
use omnirgb::color::Rgb;
use omnirgb::keys::{QuietTerminal, Watcher};
use omnirgb::mapper::{self, Host, Map};
use omnirgb::{drivers, ipc, layout};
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
    let r = ipc::request(&req).map_err(|e| format!("se perdió la conexión con omnirgbd: {e}"))?;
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
}

pub fn run(args: &[String]) {
    let kb = args.get(1).filter(|a| !a.starts_with("--")).map(String::as_str).unwrap_or("");
    let (id, st) = get_state(kb);
    let k = find(&id).unwrap_or_else(|e| die(e));
    let (vid, pid) = (k["info"]["vid"].as_u64().unwrap_or(0) as u16, k["info"]["pid"].as_u64().unwrap_or(0) as u16);

    if args.iter().any(|a| a == "--reset") {
        if let Err(e) = drivers::delete_calibration(vid, pid, &st.layout) {
            die(e);
        }
        call(json!({ "cmd": "reload_calibration", "kb": id }));
        println!("Mapa borrado: {id} vuelve al de fábrica.");
        return;
    }

    let slots = k["led_slots"].as_u64().unwrap_or(126) as usize;
    let live = k["info"]["caps"]["always_streams"] == true;
    let wait = parse_speed(opt(args, "--speed").unwrap_or("normal")).unwrap_or_else(|| die(format!("velocidad: {SPEEDS}")));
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

    println!("\nMAPEADOR  {}  ({id})", k["info"]["name"].as_str().unwrap_or(""));
    if colors {
        println!("El teclado se pinta de rojo, verde y azul en {} rondas.", mapper::digits(0, slots).len());
        println!("Pulsa, de una en una, todas las teclas del color que te pida. Las apagadas no.");
    } else {
        println!("Se enciende una luz blanca: pulsa esa tecla. Si no ves ninguna, espera {} s.", wait.as_secs_f32());
    }
    println!("Deja esta ventana al frente. Cancelar: Ctrl+C. Nada se guarda hasta el final.");
    print!("Enter para empezar… ");
    io::stdout().flush().ok();
    let mut line = String::new();
    if io::stdin().read_line(&mut line).unwrap_or(0) == 0 {
        return;
    }
    std::thread::sleep(Duration::from_millis(400));

    let mut keys = Watcher::open(vid, pid).unwrap_or_else(|e| die(format!("no se pueden leer las teclas: {e}")));
    let mut lights = Lights { id: id.clone(), live };
    let quiet = QuietTerminal::new();
    let result: Result<Option<(Map, Vec<String>)>, String> = if colors {
        mapper::by_colors(&mut lights, &mut keys, slots, wait)
    } else {
        mapper::one_by_one(&mut lights, &mut keys, start..=end, slots, wait).map(|m| m.map(|m| (m, Vec::new())))
    };
    drop(quiet);
    let finish = |msg: &str| {
        let _ = ask(json!({ "cmd": "reload_calibration", "kb": id }));
        let _ = ask(json!({ "cmd": "probe_end", "kb": id }));
        println!("\n{msg}");
    };
    let (map, bad) = match result {
        Err(e) => return finish(&format!("Error: {e}. No se guardó nada.")),
        Ok(None) => return finish("Cancelado. No se guardó nada."),
        Ok(Some((m, _))) if m.is_empty() => return finish("No se reconoció ninguna tecla. No se guardó nada."),
        Ok(Some(r)) => r,
    };
    if !bad.is_empty() {
        let names: Vec<String> = bad.iter().map(|k| layout::label(k)).collect();
        println!("\nDudosas (faltó pulsarlas o fue en otro color; quedan como estaban): {}", names.join(", "));
    }
    let all = mapper::merge(&drivers::load_calibration(vid, pid, &st.layout), &map);
    match drivers::save_calibration(vid, pid, &st.layout, &all) {
        Ok(p) => finish(&format!("Guardadas {} teclas en {}", map.len(), p.display())),
        Err(e) => finish(&format!("No se pudo guardar: {e}")),
    }
}
