#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use flate2::read::GzDecoder;
use std::env;
use std::fs;
use std::io::Cursor;
use std::path::PathBuf;
use std::process::Command;
use std::time::{Duration, SystemTime, UNIX_EPOCH};
use tar::Archive;

static PAYLOAD: &[u8] = include_bytes!("../target/portable_payload.tar.gz");

fn create_extract_dir() -> Result<PathBuf, String> {
    let pid = std::process::id();
    let ts = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_millis())
        .unwrap_or(0);
    let dir = env::temp_dir().join(format!("SystemDetails_Portable_{}_{}", pid, ts));
    fs::create_dir_all(&dir).map_err(|e| format!("Failed to create temp directory: {}", e))?;
    Ok(dir)
}

fn cleanup_dir(dir: &PathBuf) {
    for _ in 0..25 {
        if !dir.exists() {
            return;
        }
        if fs::remove_dir_all(dir).is_ok() {
            return;
        }
        std::thread::sleep(Duration::from_millis(200));
    }
}

fn main() {
    let extract_dir = match create_extract_dir() {
        Ok(d) => d,
        Err(_) => std::process::exit(1),
    };

    let unpack_res = {
        let gz = GzDecoder::new(Cursor::new(PAYLOAD));
        let mut archive = Archive::new(gz);
        archive.unpack(&extract_dir)
    };

    if unpack_res.is_err() {
        cleanup_dir(&extract_dir);
        std::process::exit(1);
    }

    let app_exe = extract_dir.join("SystemDetails.exe");
    let args: Vec<String> = env::args().skip(1).collect();

    let mut cmd = Command::new(&app_exe);
    cmd.args(&args).current_dir(&extract_dir);
    if let Ok(self_exe) = env::current_exe() {
        cmd.env("PORTABLE_EXECUTABLE_FILE", self_exe);
    }

    let exit_code = match cmd.status() {
        Ok(st) => st.code().unwrap_or(0),
        Err(_) => 1,
    };

    cleanup_dir(&extract_dir);
    std::process::exit(exit_code);
}
