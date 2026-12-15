use std::{env, path::Path};

fn main() {
    // tauri-build copies externalBin even for cargo check. Only development
    // builds may run directly from the Python sources without a sidecar.
    let target = env::var("TARGET").unwrap();
    let ext = if target.contains("windows") {
        ".exe"
    } else {
        ""
    };
    let binary = format!("binaries/bci-tcm-bridge-{target}{ext}");
    if env::var("PROFILE").unwrap() == "debug" && !Path::new(&binary).is_file() {
        println!("cargo:rerun-if-changed={binary}");
        let mut config: serde_json::Value =
            serde_json::from_str(&env::var("TAURI_CONFIG").unwrap_or_else(|_| "{}".into()))
                .unwrap();
        config["bundle"]["externalBin"] = serde_json::json!([]);
        env::set_var("TAURI_CONFIG", config.to_string());
    }
    tauri_build::build();
}
