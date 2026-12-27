use std::{env, fs::File, path::PathBuf};

fn main() {
    tauri_build::build();

    // Tauri 2's generate_context! unconditionally decodes an RGBA PNG on Unix,
    // even with an empty bundle icon list. Supply a blank pixel only to rustc.
    // The bundler still reads the unmodified, icon-free tauri.conf.json.
    let pixel = PathBuf::from(env::var_os("OUT_DIR").unwrap()).join("blank.png");
    let mut encoder = png::Encoder::new(File::create(&pixel).unwrap(), 1, 1);
    encoder.set_color(png::ColorType::Rgba);
    encoder
        .write_header()
        .unwrap()
        .write_image_data(&[0; 4])
        .unwrap();

    let mut overrides: serde_json::Value = env::var("TAURI_CONFIG")
        .map(|json| serde_json::from_str(&json).unwrap())
        .unwrap_or_default();
    let mut images = vec![pixel];
    // In dev mode Tauri also overrides the Dock image. Keep the system default.
    if cfg!(target_os = "macos") && env::var_os("CARGO_FEATURE_CUSTOM_PROTOCOL").is_none() {
        let generic = PathBuf::from("/System/Library/CoreServices/CoreTypes.bundle/Contents/Resources/GenericApplicationIcon.icns");
        if generic.is_file() {
            images.push(generic);
        }
    }
    overrides["bundle"]["icon"] = serde_json::json!(images);
    println!("cargo:rustc-env=TAURI_CONFIG={overrides}");
}
