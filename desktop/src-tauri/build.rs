use std::path::PathBuf;

fn main() {
    // libmpv (shinchiro mpv-dev build): scripts/fetch-libmpv.ps1 puts libmpv-2.dll + libmpv.dll.a here.
    let manifest = PathBuf::from(std::env::var("CARGO_MANIFEST_DIR").unwrap());
    let libdir = manifest.join("libmpv");
    let dll = libdir.join("libmpv-2.dll");
    if !dll.exists() {
        panic!(
            "libmpv not found at {}. Run: powershell -ExecutionPolicy Bypass -File scripts\\fetch-libmpv.ps1",
            dll.display()
        );
    }
    println!("cargo:rustc-link-search=native={}", libdir.display());
    println!("cargo:rerun-if-changed=libmpv/libmpv-2.dll");

    // `tauri dev` / `cargo run`: the exe looks for the DLL next to itself.
    let out = PathBuf::from(std::env::var("OUT_DIR").unwrap());
    if let Some(profile_dir) = out.ancestors().nth(3) {
        let _ = std::fs::copy(&dll, profile_dir.join("libmpv-2.dll"));
    }

    // Discord application id from the repo's .env.local (git-ignored) or the environment; empty = presence off.
    let env_file = manifest.join("..").join("..").join(".env.local");
    println!("cargo:rerun-if-changed={}", env_file.display());
    println!("cargo:rerun-if-env-changed=DISCORD_APP_ID");
    let from_file = std::fs::read_to_string(&env_file).ok().and_then(|t| {
        t.lines().filter_map(|l| l.trim().strip_prefix("DISCORD_APP_ID=")).next().map(|v| v.trim().trim_matches('"').to_string())
    });
    let id = std::env::var("DISCORD_APP_ID").ok().filter(|v| !v.is_empty()).or(from_file).unwrap_or_default();
    println!("cargo:rustc-env=LARPIFY_DISCORD_APP_ID={id}");

    tauri_build::build()
}
