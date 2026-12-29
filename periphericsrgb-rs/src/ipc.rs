//! Local control socket: one JSON request per line, one JSON reply per line.
//! Only the current user can connect: a 0600 socket on Linux; on Windows, a loopback
//! port whose secret lives in a file of the user's profile.

use crate::color::Rgb;
use crate::engine::Engine;
use crate::layout;
use crate::model::LightingState;
use crate::profile;
use serde_json::{json, Value};
use std::io::{self, BufRead, BufReader, Write};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;

#[cfg(unix)]
mod unix;
#[cfg(unix)]
use unix as transport;
#[cfg(windows)]
mod tcp;
#[cfg(windows)]
use tcp as transport;

pub use transport::{bind, Listener};

pub static STOP: AtomicBool = AtomicBool::new(false);

/// Answers the clients of a listener made by [`bind`], forever.
pub fn serve(listener: Listener, engine: Arc<Engine>) {
    loop {
        let Ok((stream, _)) = listener.accept() else { continue };
        let engine = engine.clone();
        std::thread::spawn(move || {
            let _ = client(stream, &engine);
        });
    }
}

fn client(stream: transport::Stream, engine: &Engine) -> io::Result<()> {
    let mut out = stream.try_clone()?;
    let mut input = BufReader::new(stream);
    transport::check_client(&mut input)?;
    for line in input.lines() {
        let line = line?;
        let reply = match serde_json::from_str::<Value>(&line) {
            Ok(req) => handle(&req, engine).unwrap_or_else(|e| json!({ "ok": false, "error": e })),
            Err(e) => json!({ "ok": false, "error": e.to_string() }),
        };
        writeln!(out, "{reply}")?;
    }
    Ok(())
}

pub fn handle(req: &Value, engine: &Engine) -> Result<Value, String> {
    let cmd = req["cmd"].as_str().unwrap_or("");
    let kb_arg = req["kb"].as_str().unwrap_or("");
    let slot = || engine.find(kb_arg).ok_or_else(|| format!("teclado '{kb_arg}' no encontrado"));
    match cmd {
        "list" => {
            let list: Vec<Value> = engine
                .slots
                .iter()
                .map(|s| {
                    let kb = s.kb.lock().unwrap();
                    json!({
                        "info": kb.info, "layout": kb.state.layout, "strategy": kb.strategy(),
                        "runs_on": kb.runs_on(), "runs_on_note": kb.runs_on_note(),
                        "storage": kb.state.storage, "pc_available": kb.pc_available(),
                        "led_slots": kb.led_slots(), "error": *s.last_error.lock().unwrap(),
                    })
                })
                .collect();
            Ok(json!({ "ok": true, "keyboards": list }))
        }
        "get" => {
            let s = slot()?;
            let kb = s.kb.lock().unwrap();
            Ok(json!({ "ok": true, "id": kb.info.id, "state": kb.state }))
        }
        "set" => {
            let s = slot()?;
            let mut st: LightingState = serde_json::from_value(req["state"].clone()).map_err(|e| e.to_string())?;
            st.normalize();
            {
                let mut kb = s.kb.lock().unwrap();
                let layout_changed = kb.state.layout != st.layout;
                kb.state = st;
                if layout_changed {
                    kb.reload_calibration();
                }
            }
            s.touch();
            engine.save_active_profile(&s);
            Ok(json!({ "ok": true }))
        }
        "frame" => {
            let s = slot()?;
            let kb = s.kb.lock().unwrap();
            // Show what the keyboard really shows: boards holding one stored picture get
            // that still picture, not the animation they cannot play.
            let still = kb.strategy() == crate::keyboard::Strategy::Snapshot;
            let f = if still {
                kb.render(0.0, 0.0, true)
            } else {
                kb.render(engine.now(), *engine.audio_level.lock().unwrap(), false)
            };
            let colors: serde_json::Map<String, Value> = f.into_iter().map(|(k, c)| (k, json!(c.to_hex()))).collect();
            Ok(json!({ "ok": true, "colors": colors }))
        }
        "probe" => {
            let s = slot()?;
            engine.probe(&s, req["index"].as_u64().unwrap_or(0) as usize)?;
            Ok(json!({ "ok": true }))
        }
        // Show one frame (colors by LED index). On flash-backed boards: one flash write.
        "paint" => {
            let s = slot()?;
            let leds = req["leds"].as_array().ok_or("falta leds")?;
            let leds: Option<Vec<Rgb>> = leds.iter().map(|c| c.as_str().and_then(Rgb::from_hex)).collect();
            engine.paint(&s, leds.ok_or("color inválido")?);
            Ok(json!({ "ok": true }))
        }
        "quit" => {
            STOP.store(true, Ordering::SeqCst);
            Ok(json!({ "ok": true }))
        }
        "busy" => Ok(json!({ "ok": true, "busy": slot()?.busy() })),
        "probe_end" => {
            engine.probe_end(&*slot()?);
            Ok(json!({ "ok": true }))
        }
        "reload_calibration" => {
            let s = slot()?;
            s.kb.lock().unwrap().reload_calibration();
            s.touch();
            Ok(json!({ "ok": true }))
        }
        "layouts" => {
            layout::reload();
            let l: Vec<Value> = layout::all().iter().map(|l| json!({ "id": l.id, "name": l.name, "keys": l.keys.len() })).collect();
            Ok(json!({ "ok": true, "layouts": l }))
        }
        "profiles" => Ok(json!({ "ok": true, "active": profile::active_name(), "profiles": profile::list() })),
        "load_profile" => {
            let name = req["name"].as_str().ok_or("falta name")?;
            profile::set_active_name(name).map_err(|e| e.to_string())?;
            for s in &engine.slots {
                let mut kb = s.kb.lock().unwrap();
                let layout = kb.state.layout.clone();
                if let Some(st) = profile::load_state(name, kb.info.profile_key, &layout) {
                    kb.state = st;
                    kb.reload_calibration();
                }
                drop(kb);
                s.touch();
            }
            Ok(json!({ "ok": true }))
        }
        "save_profile" => {
            let name = req["name"].as_str().ok_or("falta name")?;
            let guards: Vec<_> = engine.slots.iter().map(|s| s.kb.lock().unwrap()).collect();
            let states: Vec<(&str, &LightingState)> = guards.iter().map(|k| (k.info.profile_key, &k.state)).collect();
            profile::save_states(name, &states).map_err(|e| e.to_string())?;
            Ok(json!({ "ok": true }))
        }
        _ => Err(format!("comando desconocido: {cmd}")),
    }
}

/// Client side: one request, one reply.
pub fn request(req: &Value) -> io::Result<Value> {
    let mut s = transport::connect()?;
    writeln!(s, "{req}")?;
    let mut line = String::new();
    BufReader::new(s).read_line(&mut line)?;
    serde_json::from_str(&line).map_err(|e| io::Error::new(io::ErrorKind::InvalidData, e))
}
