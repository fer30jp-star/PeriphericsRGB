//! Hardware check, Redragon only: key groups, to be looked at. Arg "store" exits like
//! the daemon (groups saved on the keyboard); otherwise live colors are just dropped.
use periphericsrgb::{color::Rgb, detect, drivers::Driver, engine::Engine, model::Effect};
use std::sync::atomic::{AtomicBool, Ordering};

fn main() {
    let d: Vec<Box<dyn Driver>> = detect::scan().into_iter().filter(|d| d.profile_key() == "evision").collect();
    let e = Engine::from_drivers(d);
    let slot = e.slots.first().expect("no Redragon").clone();
    {
        let mut kb = slot.kb.lock().unwrap();
        kb.state = periphericsrgb::model::LightingState::new("redragon_k585");
        kb.state.base_mut().color = Rgb::new(0, 0, 255);
        // Arg "fx <effect>": one host-rendered effect on the whole board instead of groups.
        let a: Vec<String> = std::env::args().collect();
        if let Some(e) = a.iter().position(|x| x == "fx").and_then(|i| a.get(i + 1)).and_then(|x| Effect::parse(x)) {
            kb.state.base_mut().effect = e;
        } else { for (name, c, e, keys) in [
            ("wasd", Rgb::new(0, 255, 0), Effect::Static, "W A S D"),
            ("odd", Rgb::new(255, 0, 0), Effect::Static, "ESC FN N P B LALT SPACE"),
            ("g", Rgb::new(255, 0, 255), Effect::Breathing, "G1 G2 G3 G4 G5"),
        ] {
            let i = kb.state.create_group(name, c);
            kb.state.groups[i].effect = e;
            for k in keys.split(' ') {
                kb.state.add_key(i, &format!("KEY_{k}"));
            }
        } }
    }
    let stop = AtomicBool::new(false);
    std::thread::scope(|s| {
        s.spawn(|| e.run(&stop));
        std::thread::sleep(std::time::Duration::from_secs(9));
        stop.store(true, Ordering::SeqCst);
    });
    println!("error: {:?}", slot.last_error.lock().unwrap());
    if std::env::args().any(|a| a == "store") {
        e.shutdown();
    }
}
