#![cfg_attr(windows, windows_subsystem = "windows")]
//! omnirgbd: keeps every keyboard lit as configured (groups included) and serves
//! the control socket. Run it as a systemd user service (contrib/omnirgbd.service).

use omnirgb::{engine::Engine, ipc, paths};
use std::sync::atomic::Ordering;
use std::sync::Arc;

#[cfg(unix)]
extern "C" fn on_signal(_: libc::c_int) {
    ipc::STOP.store(true, Ordering::SeqCst);
}

fn main() {
    #[cfg(unix)]
    unsafe {
        libc::signal(libc::SIGINT, on_signal as *const () as libc::sighandler_t);
        libc::signal(libc::SIGTERM, on_signal as *const () as libc::sighandler_t);
    }
    // Two of these would fight over the keyboards.
    if ipc::request(&serde_json::json!({ "cmd": "profiles" })).is_ok() {
        eprintln!("omnirgbd: ya está corriendo");
        return;
    }
    if ipc::STOP.load(Ordering::SeqCst) {
        return;
    }
    let engine = Arc::new(Engine::scan());
    if engine.slots.is_empty() {
        eprintln!("omnirgbd: no se encontró ningún teclado compatible (¿permisos udev?)");
    }
    for s in &engine.slots {
        let kb = s.kb.lock().unwrap();
        println!(
            "omnirgbd: {} ({}) en {} · layout {} · {:?}",
            kb.info.name, kb.info.id, kb.info.node, kb.state.layout, kb.strategy()
        );
    }
    let e = engine.clone();
    std::thread::spawn(move || {
        if let Err(err) = ipc::serve(e) {
            eprintln!("omnirgbd: socket {}: {err}", paths::socket_path().display());
            ipc::STOP.store(true, Ordering::SeqCst);
        }
    });
    println!("omnirgbd: escuchando en {}", paths::socket_path().display());
    engine.run(&ipc::STOP);
    println!("omnirgbd: deteniendo…");
    engine.shutdown();
    let _ = std::fs::remove_file(paths::socket_path());
}
