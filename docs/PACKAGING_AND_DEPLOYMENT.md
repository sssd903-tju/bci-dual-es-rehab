# 智针脑康 desktop deployment · 0.2.0

The Tauri v2 window embeds the Vue console and starts a local, one-file Python bridge. The installed application uses synthetic EEG and a mock stimulator. **Use fictional profiles on an isolated research bench only.** Packaging does not establish suitability for patient use or physical stimulation.

## Prepare an offline build host

Build separately on each target OS and architecture. Use the repository root as the working directory. The Python interpreter, Rust host triple and native frontend dependencies must match the target architecture.

- Provision Python 3.11 with NumPy, SciPy and PyInstaller, a compatible Node/npm toolchain and the platform-specific `clinical-console/node_modules` including the Tauri v2 API and CLI. The reference macOS build uses PyInstaller 6.22.3, NumPy 2.4.2, SciPy 1.17.0 and Cargo 1.92.0.
- Keep `clinical-console/package-lock.json` and `clinical-console/src-tauri/Cargo.lock` with the source. Prepare the Cargo registry and crate cache for the target before disconnecting the host. Both scripts set `CARGO_NET_OFFLINE=true` and `npm_config_offline=true`. They do not install dependencies. Missing native build tools and installer resources must be provisioned separately.
- Use the macOS SDK and command-line build tools on Mac. For Windows, use the Python launcher, MSVC C++ build tools, Windows SDK and a matching MSVC Rust toolchain. Pre-stage Tauri's WiX, NSIS and required plugin caches for offline packaging. The target PC must already have WebView2. The installers skip downloading it.
- Generated icons are included in `clinical-console/src-tauri/icons/`. Run `python3 scripts/generate_app_icons.py` to regenerate the PNG, ICO and ICNS files from the wave design in `BrandMark.vue`.

## Build the release

### macOS

```sh
./scripts/build_macos_release.sh
```

The script runs the Python suite with the framework Python 3.11, builds the sidecar, runs Vue type checking and Vite, then invokes `npm --prefix clinical-console run tauri -- build --bundles app,dmg`. Tauri's build hook runs the frontend build again for direct CLI users. Find the application in `clinical-console/src-tauri/target/release/bundle/macos/智针脑康.app` and the disk image in the adjacent `dmg/` directory. Check for `Contents/MacOS/bci-tcm-bridge` inside the app. Copy the entire app when installing from the disk image. The shell declares macOS 11.0 as its minimum. Test the embedded Python and scientific libraries on the oldest intended host.

### Windows

```powershell
.\scripts\build_windows_release.ps1
```

The script uses `py -3.11`, stops on failed tests or build commands, and runs `npm.cmd --prefix clinical-console run tauri -- build --bundles msi,nsis`. Under `clinical-console\src-tauri\target\release\bundle\`, choose the `msi\*.msi` or `nsis\*.exe` installer. Confirm that the installed directory contains both the console and `bci-tcm-bridge.exe`. The bridge executable alone starts an API service.

For either platform, record the build environment, release version and artifact checksums. Signing credentials are external to this repository. Verify signatures and any required notarization under the site's distribution policy before redistribution.

## Verify components independently

The following macOS checks use no listening sockets. Run the frontend build before checking the embedded release assets.

```sh
PY=/Library/Frameworks/Python.framework/Versions/3.11/bin/python3
PYTHONPATH=src "$PY" -m unittest discover -s tests -v
/opt/homebrew/bin/npm --prefix clinical-console run build
/opt/homebrew/bin/cargo check --offline --manifest-path clinical-console/src-tauri/Cargo.toml
/opt/homebrew/bin/cargo test --offline --manifest-path clinical-console/src-tauri/Cargo.toml --lib
"$PY" scripts/build_sidecar.py
/opt/homebrew/bin/cargo check --offline --manifest-path clinical-console/src-tauri/Cargo.toml --release --features custom-protocol
```

Check for zero failures, `max_abs_diff=0.0` and `future_leakage=0.0`. The sidecar helper reads the host from `rustc -vV`. PyInstaller uses `packaging/bci_tcm_bridge.spec` and writes `dist/bci-tcm-bridge[.exe]`. The helper stages an executable copy as `clinical-console/src-tauri/binaries/bci-tcm-bridge-<triple>[.exe]`. Tauri removes the target suffix when it places the sidecar next to the desktop executable. Rebuild this binary after Python or bundled config changes.

On a host that permits local sockets, smoke-test the packaged bridge separately with a disposable data directory.

```sh
DATA=$(mktemp -d)
dist/bci-tcm-bridge --host 127.0.0.1 --port 0 --no-static --data-dir "$DATA" --port-file "$DATA/ready.json"
```

The single stdout line begins with `BCI_TCM_BRIDGE_READY ` followed by JSON containing the host, actual bound port, Python PID and data directory. The port file is replaced atomically and may remain after exit. Check `http://127.0.0.1:<port>/api/system/info` against the current line. Expect `frozen` to be true. Use Ctrl+C to stop. PyInstaller 6.22.3's SciPy hook may report a missing `scipy.special._cdflib` with SciPy 1.17.0. Verify actual startup and both modes before accepting a build.

For development, set `CARGO_NET_OFFLINE=true` and run `npm --prefix clinical-console run tauri -- dev`. The supervisor first looks beside the current executable, then in the target-specific staging directory. Debug builds can fall back to `python3 -m bci_tcm_rehab.bridge.server` with the repository's `src/` on `PYTHONPATH`. Set `BCI_TCM_PYTHON` to an absolute interpreter path if needed. A debug check can run without a sidecar. Release packaging requires the actual executable. No placeholder is used.

## Runtime files and backup

In **系统与硬件设置 → 运行环境与系统打包状态**, check the bridge address, PID, packaging mode and data path. Use **打开数据目录** to locate the files. The desktop chooses an ephemeral loopback port. Browser development continues to use Vite on 5173 and the bridge on 8780.

| Platform | Default desktop data directory |
| --- | --- |
| macOS | `~/Library/Application Support/bci-tcm-rehab` |
| Windows | `%LOCALAPPDATA%\bci-tcm-rehab`, falling back to `~\AppData\Local\bci-tcm-rehab` |
| Linux | `$XDG_DATA_HOME/bci-tcm-rehab`, falling back to `~/.local/share/bci-tcm-rehab` |

An explicit bridge `--data-dir` takes precedence over `BCI_TCM_DATA_DIR`. Set the environment variable to an absolute path before desktop launch to relocate the data. An explicit `--recordings` overrides just the recording location. Without a data override, the source bridge keeps its working-directory `recordings/` and has no file log.

```text
<data_dir>/
  configs/                         reserved for local files
  logs/bridge.log                  2 MiB with three rotating backups
  recordings/patients.json         simulated profiles
  recordings/<patient>/<session>/
    session_meta.json
    events.jsonl
    telemetry.jsonl
    eeg_snapshot.npz
```

The frozen bridge loads its validated defaults from the bundled `configs/default_system.json`. It does not apply files dropped into the writable config folder. The one-file extraction directory is temporary.

1. Stop the session and wait for the session to appear in history. Quit the desktop and confirm both bridge and launcher processes have exited. Avoid multiple writers to the same archive.
2. Copy the full data directory and any separate recordings root to access-controlled backup storage. Preserve the directory hierarchy. Files are local and unencrypted. Verify checksums and retain the matching app version.
3. To test a restore, copy the backup to a separate writable location. Launch with `BCI_TCM_DATA_DIR` pointing there. Verify a profile, a completed session, metadata and its EEG archive before replacing any live data. Keep the original backup intact.

## Bench acceptance checklist

- [ ] Disconnect physical hardware. Use a restricted local account, synthetic test identities and a private data root. Keep the unauthenticated, cross-origin API on loopback and close untrusted browser pages.
- [ ] Start the installed desktop without a separate Python environment or Vite server. Verify the dynamic endpoint and `frozen` status. Inspect `logs/bridge.log` if startup fails. The supervisor waits up to 15 seconds for readiness.
- [ ] Run MI-FES and TEAS-Deqi simulations. Check live telemetry, pause, resume, stop and saved session files. Test the mock emergency stop and verify both modes stay blocked until the operator clears it with a fresh heartbeat. Never restart to clear a latch. Its state is process-local.
- [ ] While idle, use **重启后端服务**. Verify the previous PID is gone, the console reconnects to the new endpoint and history remains available.
- [ ] With disposable simulated data, exercise exit during a short run. Confirm no remaining child processes, a terminal session state, the stop audit and readable EEG data. Unix uses SIGTERM and the supervised pipe closes on both platforms. The supervisor allows 2.5 seconds for cleanup before forced termination. Compression of large sessions can exceed this interval. Treat incomplete files as a failed check and normally stop before quitting.
- [ ] Repeat after installation on every target architecture, including a backup restore. Record the results before distributing the build.
