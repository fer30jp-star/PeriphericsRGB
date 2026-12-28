//! PeriphericsRGB: RGB controller for keyboards with per-key groups that run their own
//! effects on top of the whole-keyboard effect.
//!
//! * [`effects`] composes every key's color in software (groups have priority).
//! * [`drivers`] speak each firmware's real protocol over `/dev/hidraw*`.
//! * [`engine`] drives every keyboard on its own thread; [`ipc`] exposes it to the
//!   CLI and the GUI through a local socket.

pub mod color;
pub mod detect;
pub mod drivers;
pub mod effects;
pub mod engine;
pub mod hid;
pub mod ipc;
pub mod keyboard;
pub mod keys;
pub mod layout;
pub mod mapper;
pub mod model;
pub mod paths;
pub mod profile;
pub mod service;
#[cfg(windows)]
pub mod session;
