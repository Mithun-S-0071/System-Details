use std::env;
use std::fs;
use std::path::PathBuf;
use std::process::Command;

fn main() {
    println!("cargo:rerun-if-changed=rust/app.rc");
    println!("cargo:rerun-if-changed=rust/app.manifest");
    println!("cargo:rerun-if-changed=build/icon.ico");

    if env::var("CARGO_CFG_TARGET_OS").as_deref() != Ok("windows") {
        return;
    }

    let out_dir = PathBuf::from(env::var("OUT_DIR").expect("OUT_DIR not set"));
    let res_obj = out_dir.join("app_resources.o");

    let windres_candidates = [
        "windres".to_string(),
        "x86_64-w64-mingw32-windres".to_string(),
    ];

    let mut compiled = false;
    for tool in &windres_candidates {
        if let Ok(status) = Command::new(tool)
            .args([
                "-i",
                "rust/app.rc",
                "-o",
                &res_obj.to_string_lossy(),
                "-O",
                "coff",
                "-I",
                ".",
            ])
            .status()
        {
            if status.success() {
                compiled = true;
                break;
            }
        }
    }

    if compiled {
        // Prevent MinGW GCC from linking default-manifest.o alongside our custom app.manifest
        if env::var("CARGO_CFG_TARGET_ENV").as_deref() == Ok("gnu") {
            let specs_path = out_dir.join("no_default_manifest.specs");
            let specs = "*endfile:\n%{mdaz-ftz:crtfastmath.o%s;Ofast|ffast-math|funsafe-math-optimizations:%{!shared:%{!mno-daz-ftz:crtfastmath.o%s}}} %{fvtable-verify=none:%s; fvtable-verify=preinit:vtv_end.o%s; fvtable-verify=std:vtv_end.o%s} crtend.o%s\n";
            if fs::write(&specs_path, specs).is_ok() {
                println!("cargo:rustc-link-arg=-specs={}", specs_path.display());
            }
        }
        println!("cargo:rustc-link-arg={}", res_obj.display());
    } else {
        println!("cargo:warning=windres not found; building without embedded icon/manifest resource");
    }
}
