# Phase 4 Software System Engineering & Tauri v2 Desktop Packaging Specification

**Objective**: Turn `bci_tcm_rehab` + `clinical-console` into a production-structured, self-contained **Tauri v2 desktop medical workstation** (**智针脑康**) with a PyInstaller-packaged Python backend sidecar, OS-standard writable data/log directories, dynamic port allocation, graceful medical-safety shutdown, and reproducible macOS (`.app`/`.dmg`) + Windows (`.exe`/`.msi`) release packaging.

---

## 1. Hard Constraints & Environment

- **Python**: `/Library/Frameworks/Python.framework/Versions/3.11/bin/python3` (`pyinstaller 6.22.3` is already installed).
- **Node/npm**: `/opt/homebrew/bin/npm` (`@tauri-apps/api` and `@tauri-apps/cli` are already installed in `clinical-console/node_modules`).
- **Rust/Cargo**: `/opt/homebrew/bin/cargo` (`1.92.0`), crates `tauri = "2"`, `tauri-build = "2"`, `serde`, `serde_json`, `libc` are already cached in `~/.cargo`.
- **Offline Rules**: Do NOT run `npm install`, `pip install`, or fetch network crates. Use `--offline` with `cargo` if needed.
- **No Regression**: All 43 existing Python tests MUST pass. Do NOT weaken any safety interlock or DSP causality checks.
- **Sandbox Rules**: Do NOT bind loopback sockets inside `tests/` (Codex sandbox blocks loopback sockets). Full live `.app`/`.dmg` packaging and desktop verification will be executed independently on the host after Codex completes.

---

## 2. Software System Hardening (`src/bci_tcm_rehab/`)

### 2.1 Runtime Paths & Logging (`src/bci_tcm_rehab/runtime.py`)
Create `src/bci_tcm_rehab/runtime.py` providing:
- `is_frozen() -> bool`: detects PyInstaller bundle (`getattr(sys, "frozen", False)`).
- `resolve_resource_path(relative_path: str) -> Path`: resolves bundled assets (e.g. `configs/default_system.json`) from `sys._MEIPASS` when frozen, or repository root when running from source.
- `resolve_app_data_dir(explicit: Path | None = None) -> Path`:
  - Priority: explicit argument -> `BCI_TCM_DATA_DIR` env var -> OS standard writable directory:
    - macOS (`darwin`): `~/Library/Application Support/bci-tcm-rehab`
    - Windows (`win32`): `%LOCALAPPDATA%/bci-tcm-rehab` (fallback `~/AppData/Local/bci-tcm-rehab`)
    - Other/Linux: `$XDG_DATA_HOME/bci-tcm-rehab` (fallback `~/.local/share/bci-tcm-rehab`)
- `ensure_runtime_dirs(data_dir: Path) -> dict[str, Path]`: ensures `data_dir`, `recordings/`, `logs/`, `configs/` exist and returns their paths.
- `configure_logging(log_dir: Path) -> Path`: sets up `RotatingFileHandler` (`bridge.log`, 2 MB × 3 backups) + concise stderr logging.

### 2.2 Bridge Server Production Readiness (`src/bci_tcm_rehab/bridge/server.py`)
Enhance `bridge/server.py` (preserving 100% backward compatibility with existing CLI flags & REST/SSE routes):
- Add `--data-dir <Path>` (when `--recordings` is omitted and `--data-dir` is given or `is_frozen()` is True, default recordings to `<data_dir>/recordings` and logs to `<data_dir>/logs`; keep default `Path("recordings")` when running from source without `--data-dir` so existing dev workflows stay unchanged).
- Add `--port-file <Path>`: after binding `(host, port)` (supporting `--port 0` for OS-assigned free port!), atomically write JSON `{"host": host, "port": bound_port, "pid": os.getpid(), "data_dir": str(...)}` to `--port-file`.
- Always print a single flushed machine-readable readiness line to stdout upon bind:
  `BCI_TCM_BRIDGE_READY {"host":"127.0.0.1","port":<bound_port>,"pid":<pid>,"data_dir":"..."}`
- Install `SIGTERM` / `SIGINT` signal handlers that trigger clean `server.shutdown()` in a helper thread (or stop loop) so `server.service.close()` runs deterministically (issuing `STOP_OUTPUT` and flushing `SessionRecorder`).
- Add `GET /api/system/info` returning `{version: "0.2.0", frozen: bool, pid: int, host: str, port: int, data_dir: str, recordings_dir: str, log_file: str | None, platform: str}`.
- Update `pyproject.toml` to expose `[project.scripts]`:
  - `bci-tcm-cli = "bci_tcm_rehab.app.cli:main"`
  - `bci-tcm-bridge = "bci_tcm_rehab.bridge.server:main"`

---

## 3. Standalone Python Sidecar Packaging (`packaging/` & `scripts/`)

Create:
1. `packaging/bridge_entry.py`: clean PyInstaller entry script calling `bci_tcm_rehab.bridge.server.main()`.
2. `packaging/bci_tcm_bridge.spec`: PyInstaller spec building a single-file sidecar executable (`onefile`, `console=True` so Tauri captures the `BCI_TCM_BRIDGE_READY` stdout line cleanly, `datas=[("../configs/default_system.json", "configs")]`, clean hiddenimports for `scipy` / `numpy` submodules used by `bci_tcm_rehab`, excluding heavy unused GUI libs like `tkinter`, `matplotlib`, `PyQt5`).
3. `scripts/build_sidecar.py`: cross-platform Python helper that:
   - Resolves the Rust target triple (`rustc -vV` host line, e.g. `aarch64-apple-darwin` or `x86_64-pc-windows-msvc`),
   - Runs `PyInstaller --noconfirm --clean packaging/bci_tcm_bridge.spec`,
   - Copies the resulting executable to `clinical-console/src-tauri/binaries/bci-tcm-bridge-<triple>[.exe]` with executable permissions.
4. `scripts/generate_app_icons.py`: pure-Python (stdlib `struct`/`zlib`) or crisp generator producing valid Tauri bundle icons under `clinical-console/src-tauri/icons/` (`32x32.png`, `128x128.png`, `128x128@2x.png`, `icon.png`, `icon.ico`, `icon.icns`) depicting the **智针脑康** clinical navy `#0F4C81` rounded badge + white/teal cortical wave emblem. Run it so valid icon files are committed in `clinical-console/src-tauri/icons/`.
5. `scripts/build_macos_release.sh` (executable): end-to-end macOS release pipeline (Python unit tests -> `build_sidecar.py` -> `npm --prefix clinical-console run build` -> `npm --prefix clinical-console run tauri -- build --bundles app,dmg`).
6. `scripts/build_windows_release.ps1`: equivalent Windows PowerShell release pipeline (`build_sidecar.py` -> `npm run build` -> `npm run tauri -- build --bundles msi,nsis`).

---

## 4. Tauri v2 Desktop Shell (`clinical-console/src-tauri/`)

Create a clean, minimal, offline-compilable Tauri v2 project using ONLY cached crates (`tauri = "2"`, `tauri-build = "2"`, `serde`, `serde_json`, `libc`):

```text
clinical-console/src-tauri/
├── Cargo.toml
├── build.rs
├── tauri.conf.json
├── capabilities/
│   └── default.json
├── icons/
│   ├── 32x32.png
│   ├── 128x128.png
│   ├── 128x128@2x.png
│   ├── icon.png
│   ├── icon.ico
│   └── icon.icns
└── src/
    ├── main.rs
    └── lib.rs
```

### 4.1 `tauri.conf.json`
- `productName`: `"智针脑康"`
- `version`: `"0.2.0"`
- `identifier`: `"com.bcitcm.rehab.console"`
- `build`:
  - `beforeDevCommand`: `"npm run dev"`
  - `devUrl`: `"http://127.0.0.1:5173"`
  - `beforeBuildCommand`: `"npm run build"`
  - `frontendDist`: `"../dist"`
- `app.windows[0]`: `title: "智针脑康 · 中西医融合双模式脑控电刺激工作台"`, `width: 1440`, `height: 900`, `minWidth: 1180`, `minHeight: 740`, `center: true`
- `bundle`:
  - `active: true`
  - `targets: "all"`
  - `externalBin: ["binaries/bci-tcm-bridge"]`
  - `icon: ["icons/32x32.png", "icons/128x128.png", "icons/128x128@2x.png", "icons/icon.icns", "icons/icon.ico"]`
  - `macOS`: `minimumSystemVersion: "11.0"`

### 4.2 Rust Sidecar Supervisor (`src-tauri/src/lib.rs`)
- Managed `BridgeManager` state holding `Mutex<BridgeProcess>` (`child: Option<Child>`, `url: String`, `port: u16`, `pid: u32`, `data_dir: String`, `launch_mode: String`, `last_error: Option<String>`).
- **Smart Sidecar Resolution**:
  1. Look next to `std::env::current_exe()` for `bci-tcm-bridge` (macOS `.app/Contents/MacOS/bci-tcm-bridge` or Windows `bci-tcm-bridge.exe` — where Tauri places `externalBin` at bundle time!).
  2. Fallback to `binaries/bci-tcm-bridge-<triple>[.exe]` during `cargo run` / `tauri dev`.
  3. Final dev fallback: spawn local `python3 -m bci_tcm_rehab.bridge.server` with `PYTHONPATH` pointing to repo `src/`.
- **Dynamic Port Startup**:
  - Launches sidecar with `--host 127.0.0.1 --port 0 --no-static` (and `--data-dir <app_data_dir>`).
  - Reads stdout lines in a bounded timeout loop (up to 15 s) for `BCI_TCM_BRIDGE_READY {...}` to extract the exact bound `port`, `pid`, and `data_dir`. Keeps draining stdout/stderr in background threads so child pipes never block!
- **Tauri IPC Commands**:
  - `get_bridge_endpoint() -> BridgeEndpoint` (returns current URL, port, pid, data_dir, launch_mode, running, last_error)
  - `restart_bridge() -> Result<BridgeEndpoint, String>` (gracefully stops existing child and spawns fresh one)
  - `open_data_dir() -> Result<(), String>` (opens `data_dir` in macOS Finder via `open` or Windows Explorer via `explorer`)
- **Medical-Safety Graceful Shutdown**:
  - On `RunEvent::ExitRequested` / `RunEvent::Exit`, sends `SIGTERM` (via `libc::kill(pid, libc::SIGTERM)` on Unix) and waits up to 2.5 s before fallback `child.kill()` + `child.wait()`, ensuring active electrical stimulation stops cleanly and audit logs flush with zero orphan processes.

### 4.3 Frontend Tauri Integration (`clinical-console/src/`)
- Update `clinical-console/package.json` scripts to include `"tauri": "tauri"`.
- In `clinical-console/src/services/consoleStore.ts`:
  - Import `invoke`, `isTauri` from `@tauri-apps/api/core`.
  - On startup, if `isTauri()` is true, call `invoke<BridgeEndpoint>('get_bridge_endpoint')` to set the active bridge base URL automatically (retrying briefly if sidecar is still warming up) before connecting `/api/state` and `/api/stream`.
  - Expose `desktopInfo`, `restartDesktopBridge()`, and `openDesktopDataDir()`.
  - Keep normal browser mode (`http://127.0.0.1:8780` / `5173`) working identically without errors when `!isTauri()`.
- In `clinical-console/src/views/ConsoleSettingsView.vue`:
  - Add a crisp **"运行环境与系统打包状态"** card showing runtime mode (`桌面应用 (Tauri v2)` vs `浏览器连接`), bridge endpoint/PID, data directory path, and (in Tauri mode) **"打开数据目录"** and **"重启后端服务"** buttons.

---

## 5. Documentation & Tests

- Create `docs/PACKAGING_AND_DEPLOYMENT.md` covering macOS `.app`/`.dmg` & Windows `.exe`/`.msi` build steps, directory layout, data backup, and medical bench deployment checklist.
- Update `README.md` with a concise Packaging & Desktop App section.
- Add `tests/test_runtime_packaging.py` testing:
  - `resolve_app_data_dir` (explicit, env override, platform defaults)
  - `resolve_resource_path` (source & simulated `_MEIPASS`)
  - `ensure_runtime_dirs` & rotating log configuration
  - `GET /api/system/info` handler response & `BCI_TCM_BRIDGE_READY` payload formatting (in-memory, no socket binding)
  - Icon files existence & valid PNG/ICO/ICNS magic headers.

---

## 6. Acceptance Gates

1. `PYTHONPATH=src /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 -m unittest discover -s tests -v` — 100% pass (all 43 existing + new runtime/packaging tests).
2. `/opt/homebrew/bin/npm --prefix clinical-console run build` — zero TS/Vite errors.
3. `cargo check --offline --manifest-path clinical-console/src-tauri/Cargo.toml` — zero Rust compile errors.
4. No `npm install`, no `pip install`, no git commits.
