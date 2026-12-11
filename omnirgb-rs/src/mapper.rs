//! Mapping assistant: the keyboard lights up, the user presses what is lit, and that
//! tells which LED belongs to which key.
//!
//! * One by one: a single white LED at a time (boards with live RAM colors).
//! * By colors: every LED shows its number as a sequence of colors, a few pictures in
//!   total. The only sane way on boards that store pictures in flash. One extra check
//!   round catches keys that were missed or pressed in the wrong color.

use crate::color::Rgb;
use crate::keys::{Event, Presses};
use std::collections::HashMap;
use std::time::Duration;

pub type Map = HashMap<String, u16>;

pub const COLORS: [(&str, Rgb); 3] =
    [("ROJAS", Rgb::new(255, 0, 0)), ("VERDES", Rgb::new(0, 255, 0)), ("AZULES", Rgb::new(0, 0, 255))];

/// What the assistant needs from the outside (hardware and screen).
pub trait Host {
    /// Show one frame; returns once it is visible.
    fn show(&mut self, leds: &[Rgb]) -> Result<(), String>;
    fn say(&mut self, msg: &str);
    /// A key was counted in the color round (live feedback).
    fn pressed(&mut self, _key: &str) {}
}

/// Base-4 digits of slot+1, plus a check digit. 0 = dark, 1..3 = a color.
pub fn digits(slot: usize, slots: usize) -> Vec<u8> {
    let n = data_digits(slots);
    let mut v: Vec<u8> = (0..n).map(|i| ((slot + 1) >> (2 * i) & 3) as u8).collect();
    v.push(v.iter().sum::<u8>() % 4);
    v
}

fn data_digits(slots: usize) -> usize {
    (1..).find(|n| 4usize.pow(*n as u32) > slots).unwrap_or(4)
}

pub fn decode(d: &[u8], slots: usize) -> Option<usize> {
    let (check, data) = d.split_last()?;
    if data.iter().sum::<u8>() % 4 != *check {
        return None;
    }
    let code = data.iter().enumerate().fold(0usize, |a, (i, x)| a | (*x as usize) << (2 * i));
    (1..=slots).contains(&code).then(|| code - 1)
}

/// Forget pending presses; true = cancelled.
fn drain(p: &mut dyn Presses) -> bool {
    loop {
        match p.wait(Duration::from_millis(50)) {
            Event::Key(_) => continue,
            Event::Abort => return true,
            Event::Timeout => return false,
        }
    }
}

/// Ok(None) = cancelled. `lights`: LED indexes to try, in order.
pub fn one_by_one(h: &mut dyn Host, p: &mut dyn Presses, lights: &[usize], slots: usize, wait: Duration) -> Result<Option<Map>, String> {
    let mut map = Map::new();
    let total = lights.len();
    for (n, &idx) in lights.iter().enumerate() {
        let mut leds = vec![Rgb::BLACK; slots];
        if idx < slots {
            leds[idx] = Rgb::WHITE;
        }
        h.show(&leds)?;
        // A late or double press belongs to the previous light.
        if drain(p) {
            return Ok(None);
        }
        match p.wait(wait) {
            Event::Abort => return Ok(None),
            Event::Timeout => h.say(&format!("  [{}/{total}] luz {idx}: ninguna", n + 1)),
            Event::Key(k) => {
                let old = map.insert(k.clone(), idx as u16);
                let name = k.trim_start_matches("KEY_");
                match old {
                    Some(o) => h.say(&format!("  [{}/{total}] luz {idx} = {name}  (ojo: antes dijiste que era la luz {o}; vale la última)", n + 1)),
                    None => h.say(&format!("  [{}/{total}] luz {idx} = {name}", n + 1)),
                }
            }
        }
    }
    Ok(Some(map))
}

/// Ok(None) = cancelled; otherwise the map and the keys whose colors did not add up.
pub fn by_colors(h: &mut dyn Host, p: &mut dyn Presses, slots: usize, wait: Duration) -> Result<Option<(Map, Vec<String>)>, String> {
    let codes: Vec<Vec<u8>> = (0..slots).map(|s| digits(s, slots)).collect();
    let rounds = codes[0].len();
    let mut seen: HashMap<String, Vec<u8>> = HashMap::new();
    for r in 0..rounds {
        h.say(&format!("\nRonda {} de {rounds}: cargando colores…", r + 1));
        let leds: Vec<Rgb> = codes.iter().map(|c| match c[r] { 0 => Rgb::BLACK, d => COLORS[d as usize - 1].1 }).collect();
        h.show(&leds)?;
        // Whatever was pressed while loading does not count.
        if drain(p) {
            return Ok(None);
        }
        for (i, (name, _)) in COLORS.iter().enumerate() {
            h.say(&format!("  Pulsa todas las {name}. Al terminar, espera {} s sin tocar nada.", wait.as_secs_f32()));
            let mut count = 0;
            let mut left = wait * 3; // time to look before the first press
            loop {
                match p.wait(left) {
                    Event::Abort => return Ok(None),
                    Event::Timeout => break,
                    Event::Key(k) => {
                        h.pressed(&k);
                        seen.entry(k).or_insert_with(|| vec![0; rounds])[r] = i as u8 + 1;
                        count += 1;
                        left = wait;
                    }
                }
            }
            h.say(&format!("\n    {count} pulsadas"));
        }
    }
    let mut owners: HashMap<usize, Vec<String>> = HashMap::new();
    let mut bad = Vec::new();
    for (k, d) in seen {
        match decode(&d, slots) {
            Some(s) => owners.entry(s).or_default().push(k),
            None => bad.push(k),
        }
    }
    let mut map = Map::new();
    for (s, keys) in owners {
        if let [k] = keys.as_slice() {
            map.insert(k.clone(), s as u16);
        } else {
            bad.extend(keys); // two keys claim one LED: trust neither
        }
    }
    bad.sort();
    Ok(Some((map, bad)))
}

/// New results win over older ones for the same key or the same LED.
pub fn merge(old: &Map, new: &Map) -> Map {
    let mut m: Map = old.iter().filter(|(k, v)| !new.contains_key(*k) && !new.values().any(|n| n == *v)).map(|(k, v)| (k.clone(), *v)).collect();
    m.extend(new.iter().map(|(k, v)| (k.clone(), *v)));
    m
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::cell::RefCell;
    use std::rc::Rc;

    /// A pretend user: sees the frame and presses what is lit. `real`: key -> LED.
    struct World {
        leds: Vec<Rgb>,
        real: Vec<(&'static str, usize)>,
        color: usize,
        pos: usize,
        skip_first_round_key: Option<&'static str>,
        round: usize,
    }
    struct H(Rc<RefCell<World>>);
    struct P(Rc<RefCell<World>>);
    impl Host for H {
        fn show(&mut self, l: &[Rgb]) -> Result<(), String> {
            let mut w = self.0.borrow_mut();
            w.leds = l.to_vec();
            w.pos = 0;
            w.round += 1;
            Ok(())
        }
        fn say(&mut self, m: &str) {
            if let Some(i) = COLORS.iter().position(|c| m.contains("Pulsa todas las ") && m.contains(c.0)) {
                let mut w = self.0.borrow_mut();
                w.color = i + 1;
                w.pos = 0;
            }
        }
    }
    impl Presses for P {
        fn wait(&mut self, t: Duration) -> Event {
            let mut w = self.0.borrow_mut();
            if t <= Duration::from_millis(50) {
                w.color = 9;
                return Event::Timeout;
            }
            while w.pos < w.real.len() {
                let (k, led) = w.real[w.pos];
                w.pos += 1;
                let want = if w.color == 0 { Rgb::WHITE } else { COLORS.get(w.color - 1).map(|c| c.1).unwrap_or(Rgb::WHITE) };
                if w.leds[led] == want && !(w.round == 1 && w.skip_first_round_key == Some(k)) {
                    return Event::Key(k.into());
                }
            }
            Event::Timeout
        }
    }

    fn world(skip: Option<&'static str>) -> (H, P) {
        let w = Rc::new(RefCell::new(World {
            leds: vec![], real: vec![("KEY_A", 0), ("KEY_B", 52), ("KEY_C", 127), ("KEY_D", 85)],
            color: 0, pos: 0, skip_first_round_key: skip, round: 0,
        }));
        (H(w.clone()), P(w))
    }

    #[test]
    fn codes_are_unique_and_checked() {
        for n in [50, 64, 86, 126, 128] {
            for s in 0..n {
                let d = digits(s, n);
                assert_eq!(decode(&d, n), Some(s));
                for i in 0..d.len() {
                    if d[i] != 0 {
                        let mut miss = d.clone();
                        miss[i] = 0;
                        assert_eq!(decode(&miss, n), None);
                    }
                }
            }
        }
    }

    #[test]
    fn colors_find_every_key() {
        let (mut h, mut p) = world(None);
        let (m, bad) = by_colors(&mut h, &mut p, 128, Duration::from_secs(1)).unwrap().unwrap();
        assert!(bad.is_empty());
        assert_eq!((m["KEY_A"], m["KEY_B"], m["KEY_C"], m["KEY_D"]), (0, 52, 127, 85));
    }

    #[test]
    fn a_missed_key_is_reported_not_guessed() {
        let (mut h, mut p) = world(Some("KEY_A"));
        let (m, bad) = by_colors(&mut h, &mut p, 128, Duration::from_secs(1)).unwrap().unwrap();
        assert_eq!(bad, ["KEY_A"]);
        assert_eq!(m.len(), 3);
    }

    #[test]
    fn one_by_one_and_merge() {
        let (mut h, mut p) = world(None);
        let all: Vec<usize> = (0..128).collect();
        let m = one_by_one(&mut h, &mut p, &all, 128, Duration::from_secs(1)).unwrap().unwrap();
        assert_eq!(m.len(), 4);
        let old = Map::from([("KEY_Z".into(), 52), ("KEY_A".into(), 9), ("KEY_Y".into(), 3)]);
        let x = merge(&old, &m);
        assert!(!x.contains_key("KEY_Z")); // its LED turned out to be B
        assert_eq!((x["KEY_A"], x["KEY_Y"]), (0, 3));
    }
}
