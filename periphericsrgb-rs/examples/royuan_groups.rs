//! Hardware check, ROYUAN only: one color per key group, to be looked at.
use periphericsrgb::{color::Rgb, detect, drivers::Driver, engine::Engine};
use std::sync::atomic::{AtomicBool, Ordering};

fn main() {
    let d: Vec<Box<dyn Driver>> = detect::scan().into_iter().filter(|d| d.profile_key() == "royuan").collect();
    let e = Engine::from_drivers(d);
    let slot = e.slots.first().expect("no ROYUAN").clone();
    {
        let mut kb = slot.kb.lock().unwrap();
        kb.state = periphericsrgb::model::LightingState::new("full_104");
        kb.state.base_mut().color = Rgb::new(255, 0, 0);
        for (name, c, keys) in [
            ("wasd", Rgb::new(0, 255, 0), "W A S D"),
            ("arrows", Rgb::new(0, 0, 255), "UP DOWN LEFT RIGHT"),
            ("edge", Rgb::new(0, 255, 0), "ENTER RSHIFT RCTRL RALT"),
            ("nav", Rgb::new(0, 255, 255), "INS DEL HOME END PGUP PGDN"),
            ("pad", Rgb::new(255, 0, 255), "NUM_LOCK NUM_7 NUM_4 NUM_1 NUM_SLASH NUM_8"),
        ] {
            let i = kb.state.create_group(name, c);
            for k in keys.split(' ') {
                kb.state.add_key(i, &format!("KEY_{k}"));
            }
        }
    }
    let stop = AtomicBool::new(false);
    std::thread::scope(|s| {
        s.spawn(|| e.run(&stop));
        std::thread::sleep(std::time::Duration::from_secs(6));
        stop.store(true, Ordering::SeqCst);
    });
    println!("error: {:?}", slot.last_error.lock().unwrap());
    e.shutdown();
}
