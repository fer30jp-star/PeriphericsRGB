//! Where configuration and runtime files live.

use std::path::PathBuf;

pub fn config_dir() -> PathBuf {
    if let Some(p) = std::env::var_os("XDG_CONFIG_HOME") {
        return PathBuf::from(p).join("periphericsrgb");
    }
    #[cfg(windows)]
    let base = std::env::var_os("APPDATA").map(PathBuf::from).unwrap_or_else(home);
    #[cfg(not(windows))]
    let base = home().join(".config");
    base.join("periphericsrgb")
}

/// The program was called OmniRGB: the first time, take over its settings. The old
/// folder is left as it was (the Python version uses it).
pub fn adopt_old_config() {
    let new = config_dir();
    let old = new.with_file_name("omnirgb");
    if new.exists() || !old.is_dir() {
        return;
    }
    fn copy(from: &std::path::Path, to: &std::path::Path) -> std::io::Result<()> {
        std::fs::create_dir_all(to)?;
        for e in std::fs::read_dir(from)?.flatten() {
            let target = to.join(e.file_name());
            if e.file_type()?.is_dir() { copy(&e.path(), &target)? } else { std::fs::copy(e.path(), target).map(|_| ())? }
        }
        Ok(())
    }
    // Under another name until complete, so a failed copy is tried again next time.
    let part = new.with_file_name(format!("periphericsrgb.{}.tmp", std::process::id()));
    if let Err(e) = copy(&old, &part).and_then(|_| std::fs::rename(&part, &new)) {
        eprintln!("[periphericsrgb] no se pudo copiar la configuración de {}: {e}", old.display());
        let _ = std::fs::remove_dir_all(&part);
    }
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
    if let Some(p) = std::env::var_os("PERIPHERICSRGB_SOCKET") {
        return PathBuf::from(p);
    }
    #[cfg(windows)]
    return std::env::var_os("LOCALAPPDATA").map(PathBuf::from).unwrap_or_else(home).join("periphericsrgb").join("ipc.json");
    #[cfg(not(windows))]
    std::env::var_os("XDG_RUNTIME_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("/tmp"))
        .join("periphericsrgb.sock")
}
