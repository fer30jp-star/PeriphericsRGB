//! Drives every keyboard. One worker thread per keyboard owns its driver and runs
//! only the newest pending job, so a slow write (a flash upload takes seconds) never
//! blocks anything else; the tick thread renders and schedules frames.

use crate::color::Rgb;
use crate::detect;
use crate::drivers::Driver;
use crate::keyboard::{Caps, Info, Keyboard, Strategy};
use crate::layout;
use crate::model::{KeyGroup, LightingState};
use crate::profile;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Condvar, Mutex};
use std::thread::{self, JoinHandle};
use std::time::{Duration, Instant};

const TICK: Duration = Duration::from_millis(33);
const DEBOUNCE: Duration = Duration::from_millis(150);
/// A calibration client that died must not keep the keyboard forever.
const PROBE_MAX: Duration = Duration::from_secs(600);
const KEEPALIVE: Duration = Duration::from_millis(150);

enum Job {
    Native(KeyGroup),
    Leds(Vec<Rgb>),
    Store(Vec<Rgb>),
    Exit(Option<Vec<Rgb>>),
}

struct Worker {
    queue: Arc<(Mutex<Option<Job>>, Condvar)>,
    busy: Arc<AtomicBool>,
    handle: Mutex<Option<JoinHandle<()>>>,
}

impl Worker {
    fn spawn(mut driver: Box<dyn Driver>, error: Arc<Mutex<Option<String>>>) -> Worker {
        let queue: Arc<(Mutex<Option<Job>>, Condvar)> = Arc::new((Mutex::new(None), Condvar::new()));
        let busy = Arc::new(AtomicBool::new(false));
        let (q, b) = (queue.clone(), busy.clone());
        let handle = thread::Builder::new()
            .name(format!("hw-{}", driver.id()))
            .spawn(move || loop {
                let job = {
                    let mut slot = q.0.lock().unwrap();
                    while slot.is_none() {
                        slot = q.1.wait(slot).unwrap();
                    }
                    b.store(true, Ordering::SeqCst);
                    slot.take().unwrap()
                };
                let (result, exit) = match job {
                    Job::Native(base) => (driver.apply_native(&base), false),
                    Job::Leds(leds) => (driver.send_leds(&leds), false),
                    Job::Store(leds) => (driver.store_leds(&leds), false),
                    Job::Exit(leds) => {
                        let r = match leds {
                            Some(l) => driver.store_on_exit(&l),
                            None => driver.end_direct(),
                        };
                        (r, true)
                    }
                };
                *error.lock().unwrap() = result.err().map(|e| e.to_string());
                b.store(false, Ordering::SeqCst);
                if exit {
                    return;
                }
            })
            .expect("spawn worker");
        Worker { queue, busy, handle: Mutex::new(Some(handle)) }
    }

    /// Newer jobs replace a pending one (but never a pending exit).
    fn submit(&self, job: Job) {
        let mut slot = self.queue.0.lock().unwrap();
        if !matches!(*slot, Some(Job::Exit(_))) {
            *slot = Some(job);
        }
        self.queue.1.notify_one();
    }

    fn busy(&self) -> bool {
        self.busy.load(Ordering::SeqCst) || self.queue.0.lock().unwrap().is_some()
    }
}

/// A frame shown on request (calibration) instead of the configured lighting.
struct Probe {
    leds: Vec<Rgb>,
    since: Instant,
    sent: Instant,
}

pub struct Slot {
    pub kb: Mutex<Keyboard>,
    worker: Worker,
    dirty: Mutex<Option<Instant>>,
    last_sent: Mutex<Option<(Instant, Vec<Rgb>)>>,
    probe: Mutex<Option<Probe>>,
    pub last_error: Arc<Mutex<Option<String>>>,
}

impl Slot {
    /// A hardware write is running or pending.
    pub fn busy(&self) -> bool {
        self.worker.busy()
    }

    /// Schedule writing the current state (after a short debounce).
    pub fn touch(&self) {
        *self.dirty.lock().unwrap() = Some(Instant::now());
    }
}

pub struct Engine {
    pub slots: Vec<Arc<Slot>>,
    t0: Instant,
    pub audio_level: Mutex<f32>,
}

impl Engine {
    pub fn from_drivers(drivers: Vec<Box<dyn Driver>>) -> Engine {
        let active = profile::active_name();
        let slots = drivers
            .into_iter()
            .map(|mut d| {
                let (vid, pid) = d.vid_pid();
                let caps = Caps {
                    max_stream_fps: d.max_stream_fps(),
                    always_streams: d.always_streams(),
                    groups: d.groups(),
                    effects: d.effects(),
                    led_probe_safe: d.led_probe_safe(),
                    led_count: d.led_count(),
                    note: d.per_key_note(),
                };
                let info = Info {
                    id: d.id(),
                    name: d.name().to_string(),
                    node: d.node().to_string(),
                    vid,
                    pid,
                    profile_key: d.profile_key(),
                    caps,
                };
                let default_layout = layout::default_for(vid, pid).unwrap_or_else(|| "full_104".into());
                let state = profile::load_state(&active, info.profile_key, &default_layout)
                    .unwrap_or_else(|| LightingState::new(&default_layout));
                let map = d.led_map().clone();
                let error = Arc::new(Mutex::new(None));
                
                Arc::new(Slot {
                    kb: Mutex::new(Keyboard::new(info, map, state)),
                    worker: Worker::spawn(d, error.clone()),
                    dirty: Mutex::new(Some(Instant::now() - DEBOUNCE)),
                    last_sent: Mutex::new(None),
                    probe: Mutex::new(None),
                    last_error: error,
                })
            })
            .collect();
        Engine { slots, t0: Instant::now(), audio_level: Mutex::new(0.0) }
    }

    pub fn scan() -> Engine {
        Engine::from_drivers(detect::scan())
    }

    pub fn now(&self) -> f32 {
        self.t0.elapsed().as_secs_f32()
    }

    /// Keyboard by id, name or profile key ("evision", "royuan", "320f"...).
    pub fn find(&self, q: &str) -> Option<Arc<Slot>> {
        let q = q.to_lowercase();
        self.slots
            .iter()
            .find(|s| {
                let kb = s.kb.lock().unwrap();
                kb.info.id == q || kb.info.id.contains(&q) || kb.info.name.to_lowercase().contains(&q)
            })
            .cloned()
            .or_else(|| if q.is_empty() || q == "keyboard" { self.slots.first().cloned() } else { None })
    }

    /// Light one LED in white (calibration). Refused where it means flash writes.
    pub fn probe(&self, slot: &Slot, index: usize) -> Result<(), String> {
        let kb = slot.kb.lock().unwrap();
        if !kb.info.caps.led_probe_safe {
            return Err(kb.info.caps.note.to_string());
        }
        let mut leds = vec![Rgb::BLACK; kb.led_slots()];
        if index < leds.len() {
            leds[index] = Rgb::WHITE;
        }
        drop(kb);
        self.paint(slot, leds);
        Ok(())
    }

    /// Show a frame until `probe_end`. On flash-backed boards this is one flash write.
    pub fn paint(&self, slot: &Slot, leds: Vec<Rgb>) {
        let now = Instant::now();
        *slot.probe.lock().unwrap() = Some(Probe { leds: leds.clone(), since: now, sent: now });
        slot.worker.submit(Job::Leds(leds));
    }

    pub fn probe_end(&self, slot: &Slot) {
        *slot.probe.lock().unwrap() = None;
        slot.touch();
    }

    pub fn save_active_profile(&self, slot: &Slot) {
        let kb = slot.kb.lock().unwrap();
        if let Err(e) = profile::save_states(&profile::active_name(), &[(kb.info.profile_key, &kb.state)]) {
            eprintln!("[periphericsrgb] no se pudo guardar el perfil: {e}");
        }
    }

    fn tick_one(&self, slot: &Slot, t: f32, audio: f32) {
        // Calibration in progress: keep its frame alive, nothing else.
        {
            let mut probe = slot.probe.lock().unwrap();
            if let Some(p) = probe.as_mut() {
                if p.since.elapsed() < PROBE_MAX {
                    let live = slot.kb.lock().unwrap().info.caps.always_streams;
                    if live && p.sent.elapsed() >= KEEPALIVE && !slot.worker.busy() {
                        p.sent = Instant::now();
                        slot.worker.submit(Job::Leds(p.leds.clone()));
                    }
                    return;
                }
                *probe = None;
                slot.touch();
            }
        }
        let kb = slot.kb.lock().unwrap();
        let strategy = kb.strategy();
        let due = slot.dirty.lock().unwrap().is_some_and(|d| d.elapsed() >= DEBOUNCE);
        if due {
            *slot.dirty.lock().unwrap() = None;
            match strategy {
                Strategy::Native => slot.worker.submit(Job::Native(kb.state.base().clone())),
                Strategy::Snapshot => slot.worker.submit(Job::Store(kb.frame_to_leds(&kb.render(0.0, 0.0, true)))),
                Strategy::Stream => *slot.last_sent.lock().unwrap() = None,
            }
        }
        if strategy != Strategy::Stream || slot.worker.busy() {
            return;
        }
        let now = Instant::now();
        let mut last = slot.last_sent.lock().unwrap();
        if let Some((at, _)) = &*last {
            if now.duration_since(*at) < Duration::from_secs_f32(1.0 / kb.info.caps.max_stream_fps.max(1) as f32) {
                return;
            }
        }
        let leds = kb.frame_to_leds(&kb.render(t, audio, false));
        if let Some((at, prev)) = &*last {
            if *prev == leds && now.duration_since(*at) < KEEPALIVE {
                return;
            }
        }
        *last = Some((now, leds.clone()));
        slot.worker.submit(Job::Leds(leds));
    }

    /// Render/schedule loop; returns when `stop` is set.
    pub fn run(&self, stop: &AtomicBool) {
        while !stop.load(Ordering::SeqCst) {
            let t = self.now();
            let audio = *self.audio_level.lock().unwrap();
            for s in &self.slots {
                self.tick_one(s, t, audio);
            }
            thread::sleep(TICK);
        }
    }

    /// Leave every keyboard in a sensible state and stop the workers.
    pub fn shutdown(&self) {
        for s in &self.slots {
            let kb = s.kb.lock().unwrap();
            let keep = (kb.strategy() == Strategy::Stream).then(|| kb.frame_to_leds(&kb.render(0.0, 0.0, true)));
            s.worker.submit(Job::Exit(keep));
        }
        for s in &self.slots {
            if let Some(h) = s.worker.handle.lock().unwrap().take() {
                let _ = h.join();
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::HashMap;
    use std::io;

    struct Fake {
        log: Arc<Mutex<Vec<String>>>,
        ram: bool,
    }

    impl Driver for Fake {
        fn name(&self) -> &str { "fake" }
        fn node(&self) -> &str { "/dev/null" }
        fn vid_pid(&self) -> (u16, u16) { (0xFFFF, if self.ram { 1 } else { 2 }) }
        fn profile_key(&self) -> &'static str { if self.ram { "fake_ram" } else { "fake_flash" } }
        fn led_map(&self) -> &HashMap<String, u16> { crate::drivers::evision::led_map() }
        fn led_count(&self) -> usize { 126 }
        fn per_key_note(&self) -> &'static str { "" }
        fn max_stream_fps(&mut self) -> u32 { if self.ram { 30 } else { 0 } }
        fn always_streams(&mut self) -> bool { self.ram }
        fn led_probe_safe(&self) -> bool { self.ram }
        fn apply_native(&mut self, b: &KeyGroup) -> io::Result<()> {
            self.log.lock().unwrap().push(format!("native {:?}", b.effect));
            Ok(())
        }
        fn send_leds(&mut self, _l: &[Rgb]) -> io::Result<()> {
            self.log.lock().unwrap().push("leds".into());
            Ok(())
        }
        fn store_leds(&mut self, _l: &[Rgb]) -> io::Result<()> {
            self.log.lock().unwrap().push("saved".into());
            Ok(())
        }
        fn store_on_exit(&mut self, _l: &[Rgb]) -> io::Result<()> {
            self.log.lock().unwrap().push("store".into());
            Ok(())
        }
    }

    #[test]
    fn native_snapshot_stream_and_exit() {
        std::env::set_var("XDG_CONFIG_HOME", std::env::temp_dir().join("periphericsrgb-engine-test"));
        let (a, b) = (Arc::new(Mutex::new(vec![])), Arc::new(Mutex::new(vec![])));
        let e = Engine::from_drivers(vec![
            Box::new(Fake { log: a.clone(), ram: true }),
            Box::new(Fake { log: b.clone(), ram: false }),
        ]);
        let stop = AtomicBool::new(false);
        thread::scope(|s| {
            s.spawn(|| e.run(&stop));
            thread::sleep(Duration::from_millis(300));
            for slot in &e.slots {
                let mut kb = slot.kb.lock().unwrap();
                let g = kb.state.create_group("W", Rgb::new(0, 255, 0));
                kb.state.add_key(g, "KEY_W");
                drop(kb);
                slot.touch();
            }
            thread::sleep(Duration::from_millis(700));
            stop.store(true, Ordering::SeqCst);
        });
        e.shutdown();
        let a = a.lock().unwrap();
        let b = b.lock().unwrap();
        assert_eq!(a[0], "native Static");
        assert!(a.iter().filter(|x| *x == "leds").count() >= 3, "RAM board streams: {a:?}");
        assert_eq!(a.last().unwrap(), "store");
        assert_eq!(b.iter().filter(|x| *x == "saved").count(), 1, "flash board written once: {b:?}");
        assert!(e.probe(&e.slots[1], 3).is_err());
    }

    /// Calibration used to deadlock the render loop on the first keepalive.
    #[test]
    fn probe_stays_alive_and_ends() {
        std::env::set_var("XDG_CONFIG_HOME", std::env::temp_dir().join("periphericsrgb-engine-test"));
        let log = Arc::new(Mutex::new(vec![]));
        let e = Engine::from_drivers(vec![Box::new(Fake { log: log.clone(), ram: true })]);
        let stop = AtomicBool::new(false);
        thread::scope(|s| {
            s.spawn(|| e.run(&stop));
            e.probe(&e.slots[0], 3).unwrap();
            thread::sleep(Duration::from_millis(700));
            e.probe_end(&e.slots[0]);
            thread::sleep(Duration::from_millis(400));
            stop.store(true, Ordering::SeqCst);
        });
        let l = log.lock().unwrap();
        assert!(l.iter().filter(|x| *x == "leds").count() >= 3, "{l:?}");
        assert_eq!(l.last().unwrap(), "native Static");
    }
}
