//! Finds supported keyboards and picks each one's control interface.

use crate::drivers::{evision::Evision, royuan::Royuan, Driver};
use crate::hid::{node_reports, vendor_report, Kind};
pub use crate::hid::{nodes as hidraw_nodes, Node};

/// One driver per supported keyboard, bound to its lighting interface.
pub fn scan() -> Vec<Box<dyn Driver>> {
    let mut found: Vec<Box<dyn Driver>> = Vec::new();
    for n in hidraw_nodes() {
        let Some(ctl) = vendor_report(&node_reports(&n.path)) else { continue };
        let taken = found.iter().any(|d| d.vid_pid() == (n.vid, n.pid));
        match n.vid {
            0x3151 if ctl.kind == Kind::Feature && !taken => found.push(Box::new(Royuan::new(&n, ctl))),
            0x320F if ctl.usage_page == 0xFF1C && !taken => found.push(Box::new(Evision::new(&n))),
            _ => {}
        }
    }
    found
}
