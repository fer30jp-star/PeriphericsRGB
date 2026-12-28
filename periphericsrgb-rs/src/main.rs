//! periphericsrgb: command line client for periphericsrgbd.

use periphericsrgb::color::Rgb;
use periphericsrgb::model::{ColorMode, Effect, KeyGroup, LightingState, Storage};
use periphericsrgb::{detect, drivers, hid, ipc, layout};
use serde_json::{json, Value};
use std::io::{self, BufRead, IsTerminal, Write};
use std::process::{exit, Command, Stdio};
use std::time::Duration;

mod map_cmd;
mod menu;

const HELP: &str = "periphericsrgb — control de iluminación RGB

  periphericsrgb                                        menú sencillo
  periphericsrgb map <kb> [--speed V] [--metodo luz|colores] [--start N] [--end N]
                                                        mapeador: se enciende, lo pulsas y lo guarda
                                                        V: lenta, normal, rapida, o segundos de espera
  periphericsrgb map <kb> --reset                       vuelve al mapa de fábrica
  periphericsrgb storage <kb> auto|teclado|pc           dónde corre: guardado en el teclado o en vivo desde la PC
  periphericsrgb start | stop                           arranca o detiene el servicio
  periphericsrgb scan                                   teclados detectados (sin servicio)
  periphericsrgb status                                 estado de cada teclado
  periphericsrgb effect <kb> <efecto> [opciones]        efecto de todo el teclado
  periphericsrgb group list <kb>
  periphericsrgb group add <kb> <nombre> <teclas> [opciones]   ej: group add royuan WASD wasd --color #00ff00
  periphericsrgb group set <kb> <nombre> [opciones]
  periphericsrgb group del <kb> <nombre>
  periphericsrgb layout <kb> <id> | periphericsrgb layouts
  periphericsrgb profile list | load <nombre> | save <nombre>
  periphericsrgb calibrate <kb> [--start N] [--end N]   mapa de LEDs, uno por uno
  periphericsrgb effects                                efectos disponibles

opciones: --color RRGGBB --color2 RRGGBB (sin #, o entre comillas) --mode single|multicolor|cycle|random|palette
          --effect <efecto> --speed 0-100 --brightness 0-100
<kb>: evision, royuan, o parte del nombre/id.";

fn die(msg: impl std::fmt::Display) -> ! {
    eprintln!("❌ {msg}");
    // A double-clicked window would close before anyone reads this.
    if cfg!(windows) && std::env::args().len() == 1 {
        eprintln!("Enter para cerrar.");
        let _ = io::stdin().read_line(&mut String::new());
    }
    exit(1)
}

fn daemon_alive() -> bool {
    ipc::request(&json!({ "cmd": "profiles" })).is_ok()
}

fn wait_daemon(alive: bool) -> bool {
    for _ in 0..80 {
        if daemon_alive() == alive {
            return true;
        }
        std::thread::sleep(Duration::from_millis(100));
    }
    false
}

/// Through systemd where it is installed that way, else the program next to this one.
fn start_daemon() -> bool {
    if daemon_alive() {
        return true;
    }
    let systemd = cfg!(unix)
        && std::env::var_os("PERIPHERICSRGB_SOCKET").is_none()
        && Command::new("systemctl").args(["--user", "start", "periphericsrgbd"]).stderr(Stdio::null()).status().is_ok_and(|s| s.success());
    if !systemd {
        let exe = if cfg!(windows) { "periphericsrgbd.exe" } else { "periphericsrgbd" };
        let path = std::env::current_exe().ok().and_then(|p| Some(p.parent()?.join(exe))).unwrap_or_else(|| exe.into());
        let mut cmd = Command::new(path);
        cmd.stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null());
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x0000_0208); // DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        }
        if cmd.spawn().is_err() {
            return false;
        }
    }
    wait_daemon(true)
}

fn stop_daemon() -> bool {
    !daemon_alive() || (ipc::request(&json!({ "cmd": "quit" })).is_ok() && wait_daemon(false))
}

pub fn restart_daemon() {
    stop_daemon();
    if !start_daemon() {
        die("no arrancó periphericsrgbd");
    }
}

#[cfg(windows)]
fn console_init() {
    use windows_sys::Win32::System::Console::*;
    unsafe {
        SetConsoleOutputCP(65001);
        SetConsoleCP(65001);
        let h = GetStdHandle(STD_OUTPUT_HANDLE);
        let mut mode = 0;
        if GetConsoleMode(h, &mut mode) != 0 {
            SetConsoleMode(h, mode | ENABLE_VIRTUAL_TERMINAL_PROCESSING);
        }
    }
}

fn call(req: Value) -> Value {
    let reply = ipc::request(&req).unwrap_or_else(|e| {
        die(format!("no se pudo hablar con periphericsrgbd ({e}). Arráncalo con: periphericsrgb start"))
    });
    if reply["ok"] != true {
        die(reply["error"].as_str().unwrap_or("error desconocido"));
    }
    reply
}

fn get_state(kb: &str) -> (String, LightingState) {
    let r = call(json!({ "cmd": "get", "kb": kb }));
    (r["id"].as_str().unwrap_or(kb).to_string(), serde_json::from_value(r["state"].clone()).unwrap_or_else(|e| die(e)))
}

/// Keyboards whose groups are only color sectors over a plain color.
fn sectors_only(id: &str) -> bool {
    let r = call(json!({ "cmd": "list" }));
    r["keyboards"].as_array().and_then(|v| v.iter().find(|k| k["info"]["id"] == id)).is_some_and(|k| k["info"]["caps"]["groups"] == "static")
}

fn set_state(kb: &str, st: &LightingState) {
    call(json!({ "cmd": "set", "kb": kb, "state": st }));
}

fn opt<'a>(args: &'a [String], name: &str) -> Option<&'a str> {
    args.iter().position(|a| a == name).and_then(|i| args.get(i + 1)).map(String::as_str)
}

fn apply_opts(g: &mut KeyGroup, args: &[String]) {
    if let Some(c) = opt(args, "--color") {
        g.color = Rgb::from_hex(c).unwrap_or_else(|| die(format!("color inválido: {c}")));
    }
    if let Some(c) = opt(args, "--color2") {
        g.secondary_color = Rgb::from_hex(c).unwrap_or_else(|| die(format!("color inválido: {c}")));
    }
    if let Some(m) = opt(args, "--mode") {
        g.color_mode = ColorMode::parse(m).unwrap_or_else(|| die(format!("modo de color inválido: {m}")));
    }
    if let Some(e) = opt(args, "--effect") {
        g.effect = Effect::parse(e).unwrap_or_else(|| die(format!("efecto desconocido: {e} (ver: periphericsrgb effects)")));
    }
    if let Some(v) = opt(args, "--speed") {
        g.speed = v.parse::<u8>().unwrap_or_else(|_| die("velocidad 0-100")).min(100);
    }
    if let Some(v) = opt(args, "--brightness") {
        g.brightness = v.parse::<u8>().unwrap_or_else(|_| die("brillo 0-100")).min(100);
    }
}

fn swatch(c: Rgb) -> String {
    format!("\x1b[38;2;{};{};{}m■\x1b[0m {}", c.r, c.g, c.b, c.to_hex())
}

fn describe(g: &KeyGroup) -> String {
    format!(
        "{} {}  {} · {:?} · vel {} · brillo {}",
        swatch(g.color),
        g.name,
        serde_json::to_value(g.effect).unwrap().as_str().unwrap_or(""),
        g.color_mode,
        g.speed,
        g.brightness
    )
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let a = |i: usize| args.get(i).map(String::as_str).unwrap_or("");
    #[cfg(windows)]
    console_init();
    match a(0) {
        "" if io::stdin().is_terminal() => {
            if !start_daemon() {
                die("no arrancó periphericsrgbd (debe estar junto a este programa)");
            }
            menu::run();
        }
        "map" => {
            start_daemon();
            map_cmd::run(&args);
        }
        "start" => if start_daemon() { println!("✅ en marcha") } else { die("no arrancó periphericsrgbd") },
        "stop" => if stop_daemon() { println!("✅ detenido") } else { die("periphericsrgbd no se detuvo") },
        "scan" => {
            for n in detect::hidraw_nodes() {
                let ctl = hid::vendor_report(&hid::node_reports(&n.path));
                println!("{}  {:04x}:{:04x}  {}  {}", n.path, n.vid, n.pid, n.name,
                    ctl.map(|c| format!("[control: {:?} id {} {} bytes]", c.kind, c.report_id, c.size)).unwrap_or_default());
            }
            for d in detect::scan() {
                println!("✅ soportado: {} ({}) → {}", d.name(), d.id(), d.node());
            }
        }
        "status" => {
            for k in call(json!({ "cmd": "list" }))["keyboards"].as_array().cloned().unwrap_or_default() {
                println!("⌨️  {} ({})  {}", k["info"]["name"].as_str().unwrap_or(""), k["info"]["id"].as_str().unwrap_or(""), k["info"]["node"].as_str().unwrap_or(""));
                println!("    layout {} · salida {} · {}", k["layout"], k["strategy"], k["info"]["caps"]["note"].as_str().unwrap_or(""));
                println!("    ▶ {}", k["runs_on_note"].as_str().unwrap_or(""));
                if let Some(e) = k["error"].as_str() {
                    println!("    ⚠️  último error: {e}");
                }
                let (_, st) = get_state(k["info"]["id"].as_str().unwrap_or(""));
                println!("    base: {}", describe(st.base()));
                for g in st.custom() {
                    let keys: Vec<String> = g.keys.iter().map(|key| layout::label(key)).collect();
                    let off = if k["info"]["caps"]["groups"] == "static" && !st.base().is_plain_color() { " (guardado: se ve con el efecto Static)" } else { "" };
                    println!("    grupo: {}  [{}]{off}", describe(g), keys.join(" "));
                }
            }
        }
        "effect" => {
            let (_, mut st) = get_state(a(1));
            let e = Effect::parse(a(2)).unwrap_or_else(|| die(format!("efecto desconocido: {} (ver: periphericsrgb effects)", a(2))));
            st.base_mut().effect = e;
            apply_opts(st.base_mut(), &args);
            set_state(a(1), &st);
            println!("✅ {}", describe(st.base()));
        }
        "storage" => {
            let (id, mut st) = get_state(a(1));
            if a(2).is_empty() {
                println!("preferencia: {}", st.storage.label());
            } else {
                st.storage = Storage::parse(a(2)).unwrap_or_else(|| die("usa: auto, teclado o pc"));
                set_state(&id, &st);
            }
            let list = call(json!({ "cmd": "list" }));
            let k = list["keyboards"].as_array().and_then(|v| v.iter().find(|k| k["info"]["id"] == id.as_str()).cloned()).unwrap_or_default();
            println!("▶ {}", k["runs_on_note"].as_str().unwrap_or(""));
        }
        "effects" => {
            for e in Effect::ALL {
                println!("  {}", serde_json::to_value(e).unwrap().as_str().unwrap());
            }
        }
        "group" => {
            let (id, mut st) = get_state(a(2));
            if matches!(a(1), "add" | "set") && sectors_only(&id) && !st.base().is_plain_color() {
                die(format!("en este teclado los sectores solo funcionan con un color fijo. Antes usa: periphericsrgb effect {} static --mode single", a(2)));
            }
            match a(1) {
                "list" => {
                    for g in st.custom() {
                        let keys: Vec<String> = g.keys.iter().map(|k| layout::label(k)).collect();
                        println!("{}  [{}]", describe(g), keys.join(" "));
                    }
                }
                "add" => {
                    let keys = layout::parse_keys(a(4));
                    if keys.is_empty() {
                        die("indica las teclas, ej: wasd o \"w a s d\"");
                    }
                    let i = st.create_group(a(3), Rgb::new(0, 255, 100));
                    apply_opts(&mut st.groups[i], &args);
                    for k in &keys {
                        st.add_key(i, k);
                    }
                    println!("✅ grupo {}", describe(&st.groups[i]));
                    set_state(a(2), &st);
                }
                "set" => {
                    let i = st.find(a(3)).filter(|i| *i > 0).unwrap_or_else(|| die(format!("grupo '{}' no existe", a(3))));
                    apply_opts(&mut st.groups[i], &args);
                    if let Some(k) = opt(&args, "--keys") {
                        st.groups[i].keys.clear();
                        for key in layout::parse_keys(k) {
                            st.add_key(i, &key);
                        }
                    }
                    println!("✅ grupo {}", describe(&st.groups[i]));
                    set_state(a(2), &st);
                }
                "del" => {
                    let i = st.find(a(3)).filter(|i| *i > 0).unwrap_or_else(|| die(format!("grupo '{}' no existe", a(3))));
                    st.delete_group(i);
                    set_state(a(2), &st);
                    println!("✅ grupo eliminado");
                }
                _ => die(HELP),
            }
        }
        "layouts" => {
            for l in layout::all() {
                println!("  {:<16} {} ({} teclas)", l.id, l.name, l.keys.len());
            }
        }
        "layout" => {
            let (_, mut st) = get_state(a(1));
            st.layout = layout::get(a(2)).id.clone();
            set_state(a(1), &st);
            println!("✅ layout {}", st.layout);
        }
        "profile" => match a(1) {
            "list" => {
                let r = call(json!({ "cmd": "profiles" }));
                for p in r["profiles"].as_array().cloned().unwrap_or_default() {
                    let mark = if p == r["active"] { "▶" } else { " " };
                    println!("{mark} {}", p.as_str().unwrap_or(""));
                }
            }
            "load" => {
                call(json!({ "cmd": "load_profile", "name": a(2) }));
                println!("✅ perfil {} aplicado", a(2));
            }
            "save" => {
                call(json!({ "cmd": "save_profile", "name": a(2) }));
                println!("✅ perfil {} guardado", a(2));
            }
            _ => die(HELP),
        },
        "calibrate" => calibrate(&args),
        _ => println!("{HELP}"),
    }
}

fn calibrate(args: &[String]) {
    let kb = args.get(1).map(String::as_str).unwrap_or("");
    let list = call(json!({ "cmd": "list" }));
    let (id, st) = get_state(kb);
    let k = list["keyboards"].as_array().and_then(|v| v.iter().find(|k| k["info"]["id"] == id.as_str()).cloned()).unwrap_or_default();
    let (vid, pid) = (k["info"]["vid"].as_u64().unwrap_or(0) as u16, k["info"]["pid"].as_u64().unwrap_or(0) as u16);
    let slots = k["led_slots"].as_u64().unwrap_or(126) as usize;
    let start: usize = opt(args, "--start").and_then(|v| v.parse().ok()).unwrap_or(0);
    let end: usize = opt(args, "--end").and_then(|v| v.parse().ok()).unwrap_or(slots - 1);
    let mut map = drivers::load_calibration(vid, pid, &st.layout);
    println!("🔦 Calibrando {id} (layout {}): LEDs {start}..{end}.", st.layout);
    println!("   Escribe la tecla que se encendió (w, space, f1, g2…). Enter = ninguna, 'salir' = terminar.");
    let stdin = io::stdin();
    for idx in start..=end {
        call(json!({ "cmd": "probe", "kb": id, "index": idx }));
        print!("  LED {idx:3} → ");
        io::stdout().flush().ok();
        let mut line = String::new();
        if stdin.lock().read_line(&mut line).unwrap_or(0) == 0 || line.trim() == "salir" {
            break;
        }
        if let Some(key) = layout::normalize_key(&line) {
            map.retain(|_, v| *v as usize != idx);
            map.insert(key.clone(), idx as u16);
            println!("     {key} = {idx}");
        }
    }
    match drivers::save_calibration(vid, pid, &st.layout, &map) {
        Ok(p) => println!("💾 {} teclas guardadas en {}", map.len(), p.display()),
        Err(e) => eprintln!("❌ no se pudo guardar: {e}"),
    }
    call(json!({ "cmd": "reload_calibration", "kb": id }));
    call(json!({ "cmd": "probe_end", "kb": id }));
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn speeds_and_colors() {
        assert_eq!(map_cmd::parse_speed("rapida"), Some(Duration::from_secs(2)));
        assert_eq!(map_cmd::parse_speed("2,5"), Some(Duration::from_millis(2500)));
        for bad in ["0", "-1", "nan", "inf", "x", "1000"] {
            assert_eq!(map_cmd::parse_speed(bad), None);
        }
        assert_eq!(menu::parse_color("Rojo"), Some(Rgb::new(255, 0, 0)));
        assert_eq!(menu::parse_color("#ff8800"), Some(Rgb::new(255, 136, 0)));
        assert_eq!(menu::parse_color("ñandú"), None);
        assert_eq!(map_cmd::speed_choice("1"), Some(Duration::from_secs(8)));
        assert_eq!(map_cmd::speed_choice(""), Some(Duration::from_secs(4)));
    }

    #[test]
    fn every_layout_draws() {
        for l in layout::all() {
            let mapped = l.keys.iter().step_by(2).map(|k| k.id.clone()).collect();
            let doubtful = l.keys.iter().skip(1).step_by(7).map(|k| k.id.clone()).collect();
            println!("{}", l.id);
            map_cmd::draw(&l, &mapped, &doubtful);
        }
    }
}
