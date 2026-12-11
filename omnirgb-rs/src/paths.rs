//! Where configuration and runtime files live (shared with the Python version).

use std::path::PathBuf;

pub fn config_dir() -> PathBuf {
    if let Some(p) = std::env::var_os("XDG_CONFIG_HOME") {
        return PathBuf::from(p).join("omnirgb");
    }
    #[cfg(windows)]
    let base = std::env::var_os("APPDATA").map(PathBuf::from).unwrap_or_else(home);
    #[cfg(not(windows))]
    let base = home().join(".config");
    base.join("omnirgb")
}

pub fn home() -> PathBuf {
    std::env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" }).map(PathBuf::from).unwrap_or_else(|| PathBuf::from("/"))
}

pub fn profiles_dir() -> PathBuf {
    config_dir().join("profiles")
}

pub fn layouts_dir() -> PathBuf {
    config_dir().join("layouts")
}

pub fn ledmaps_dir() -> PathBuf {
    config_dir().join("ledmaps")
}

pub fn quirks_dir() -> PathBuf {
    config_dir().join("quirks")
}

/// Control socket; on Windows, a file with the local port and its secret.
pub fn socket_path() -> PathBuf {
    if let Some(p) = std::env::var_os("OMNIRGB_SOCKET") {
        return PathBuf::from(p);
    }
    #[cfg(windows)]
    return std::env::var_os("LOCALAPPDATA").map(PathBuf::from).unwrap_or_else(home).join("omnirgb").join("ipc.json");
    #[cfg(not(windows))]
    std::env::var_os("XDG_RUNTIME_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("/tmp"))
        .join("omnirgb.sock")
}
