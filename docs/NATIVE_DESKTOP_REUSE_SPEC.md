# Specification: Native Tauri v2 Desktop Workstation Reusing Reference UI (`脑机双模电刺激`)

**Objective**: Upgrade `clinical-console/` into a **native macOS Tauri v2 desktop application** (so double-clicking `启动临床控制台.command` opens a real native desktop window with automatic Python `eeg-bridge` lifecycle management — NO browser required!), directly reusing the exact UI craftsmanship, CSS design system, and typography staged in `clinical-console/_ref_ui/src/`, while cleanly rebranding everything to our project's concise name and keeping our verified `EEG0 → MI-FES → 提取 EEG1` + Three.js 3D rigged hand (`hand_l.glb` / `hand_r.glb`) system!

---

## 1. Branding & Naming Rules (Strict — Zero Legacy Remnants)

- **App / Product Name**: `脑机双模电刺激`
- **Subtitle**: `中西医融合卒中康复工作台`
- **Window Title**: `脑机双模电刺激 · 卒中康复临床控制台`
- **Tauri Identifier**: `com.bcitcm.duales.console`
- **Crate / Package Name**: `bci-dual-es-console`
- Use the product name and subtitle as plain text in the sidebar and startup splash. Leave the favicon and custom desktop artwork unset.

---

## 2. Direct Reuse of Staged Reference UI (`clinical-console/_ref_ui/src/`)

Inspect `clinical-console/_ref_ui/src/` carefully and directly adopt its refined visual architecture and polished components:
1. **CSS Design System**: Base `clinical-console/src/styles/clinical.css` directly on `_ref_ui/src/styles/clinical.css` (exact light clinical palette `#F6F7F9` / `#FAFAFB` / `#FFFFFF` / `#0F4C81` / `#0F766E` / `#B45309` / `#B91C1C`, exact sidebar rail, patient switcher/editor polish, card spacing, segmented controls, instrument bar, tabular-nums, and responsive rules), adding clean styles for our 3D hand stage & FES pulse scope.
2. **Startup Splash** (`StartupSplash.vue`) displays the title and subtitle with a brief progress animation. A click or key press skips the splash. Reduced motion bypasses it.
3. **App Shell & 5 Clinical Tabs (`App.vue`)**: Adopt `_ref_ui/src/App.vue`'s exact layout polish (left sidebar with brand, 5 tabs `训练控制台 / 信号监测 / 个体校准 / 训练记录 / 系统设置`, patient archive picker/editor with `affected_side`, `fma_ue`, `mas`, `tcm_syndrome`, `notes`, archive toggle, spacebar pause/resume shortcut, and live session status bar).
4. **Domain Functionality (Keep 100% of our verified MI-FES + 3D Hand + EEG0/EEG1 system)**:
   - Preserve our verified **`Hand3DStage.vue` + `handPoses.ts`** (`/models/hand_l.glb` & `hand_r.glb`, all 5 animated gestures: `手掌张开`, `全掌抓握`, `拇食指对捏`, `腕背伸`, `三指抓握`, orbit drag, real-time MI confidence micro-motion & FES execution!).
   - Preserve our verified **`StimWaveformScope.vue`** (biphasic charge-balanced pulse + µC safety bar), **`CorticalTopoMap.vue`**, **`EegScope.vue`** (blend the best of `_ref_ui/src/components/EegScope.vue` & our current `EegScope.vue`), **`Eeg1ReportDialog.vue`** (EEG0 vs EEG1 comparison + JSON handoff preview for Mode B), and all 5 views (`SessionControlView`, `SignalMonitorView`, `CalibrationView`, `ClinicalHistoryView`, `ConsoleSettingsView`).
   - Adapt `_ref_ui/src/components/TrialTimingBar.vue`, `CalibrationMetrics.vue`, `TrendChart.vue`, `DeleteButton.vue` cleanly wherever they elevate visual polish.
5. **Cleanup**: Delete `clinical-console/_ref_ui/` completely before finishing!

---

## 3. Native Tauri v2 Desktop Shell (`clinical-console/src-tauri/`)

Build a clean, offline-compilable Tauri v2 shell using ONLY already-cached Cargo crates (`tauri = "2"`, `tauri-build = "2"`, `serde`, `serde_json`, `libc`, `png`) and already-installed npm packages (`@tauri-apps/api`, `@tauri-apps/cli`). **Do NOT run `npm install` or fetch network crates.**

```text
clinical-console/src-tauri/
├── Cargo.toml
├── build.rs
├── tauri.conf.json
├── capabilities/
│   └── default.json
├── permissions/
│   └── bridge.toml            # Three IPC commands for the local main window
└── src/
    ├── main.rs
    └── lib.rs                # Managed Python eeg-bridge process supervisor + Tauri IPC commands + graceful SIGTERM shutdown
```

### 3.1 Automatic Python `eeg-bridge` Supervision in `src-tauri/src/lib.rs` & `eeg-bridge/eeg_bridge/server.py`
- In `eeg-bridge/eeg_bridge/server.py`:
  - Support `--port 0` (OS-assigned free port) and `--no-static`.
  - Immediately upon binding, print a flushed machine-readable readiness line to stdout:
    `EEG_BRIDGE_READY {"host":"127.0.0.1","port":<bound_port>,"pid":<pid>}`
  - Handle `SIGTERM` / `SIGINT` cleanly so `server.service.close()` issues `STOP_OUTPUT` and flushes active session recordings before exit.
  - Preserve 100% backward compatibility with all existing 28 tests in `eeg-bridge/tests/`!
- In `clinical-console/src-tauri/src/lib.rs`:
  - On Tauri app startup, automatically locate the repo's `eeg-bridge/` directory and spawn `/Library/Frameworks/Python.framework/Versions/3.11/bin/python3` (falling back to `python3` on PATH) with `PYTHONPATH=<repo>/eeg-bridge` running `-m eeg_bridge.server --host 127.0.0.1 --port 0 --no-static --recordings <repo>/eeg-bridge/recordings`.
  - Read stdout until `EEG_BRIDGE_READY {...}` arrives (bounded timeout, background drain threads for stdout/stderr so pipes never block).
  - Expose Tauri IPC commands:
    - `get_bridge_endpoint() -> { url, port, pid, running, error }`
    - `restart_bridge() -> Result<BridgeEndpoint, String>`
    - `open_recordings_dir() -> Result<(), String>` (reveals recordings folder in Finder/Explorer)
  - On `RunEvent::ExitRequested` / `RunEvent::Exit`, send `SIGTERM` on Unix and close the child’s stdin pipe. Wait up to 2.5 s for the bridge to stop simulated output and flush recordings before forcing termination and reaping the child.
- In `clinical-console/src/services/consoleStore.ts`:
  - Use `isTauri()` and `invoke('get_bridge_endpoint')` to discover the managed bridge, retrying while it starts. Browsers use the page origin. Vite proxies `/api` to `http://127.0.0.1:8780`.
- In `clinical-console/package.json`: add `"tauri": "tauri"` to `scripts`.

### 3.2 Native Desktop Launcher (`启动临床控制台.command`)
The repository launcher `启动临床控制台.command` uses the following startup order.
- Open `clinical-console/src-tauri/target/release/bundle/macos/脑机双模电刺激.app` if its property list and executable are present.
- Otherwise run `npm run tauri dev` from `clinical-console` with Cargo offline and `/opt/homebrew/bin` first on `PATH`.
- Keep `启动信号解码桥.command` working cleanly as a standalone backend launcher for debugging/browser access.

---

## 4. Acceptance Gates

1. Confirm the sidebar and splash use the product name and subtitle and that the macOS bundle has no custom application icon.
2. `clinical-console/_ref_ui/` is deleted completely.
3. `PYTHONPATH=eeg-bridge /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 -m unittest discover -s eeg-bridge/tests -v` passes **100%** (all 28+ tests, `future_leakage = 0.0`, `max_abs_diff = 0.0`).
4. `/opt/homebrew/bin/npm --prefix clinical-console run build` passes with **zero** TypeScript or Vite errors.
5. `PATH="/opt/homebrew/bin:$PATH" cargo check --offline --manifest-path clinical-console/src-tauri/Cargo.toml` and `cargo test --offline --manifest-path clinical-console/src-tauri/Cargo.toml --lib` pass with **zero** errors/warnings.
6. Do NOT run `npm install`, do NOT touch `docs/TECHNICAL_ROADMAP_AND_COLLABORATION.md`, `docs/HARDWARE_INTERFACE_CONTRACT.md`, `docs/figures/`, or `scripts/generate_architecture_figures.py`, and do NOT create git commits.
