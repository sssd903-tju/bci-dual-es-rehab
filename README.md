# 中西医融合的脑机驱动双模式电刺激卒中康复系统

Phase 1 implements two sample-clocked EEG feedback simulations in Python 3.11. The CLI always uses a seeded synthetic amplifier and an in-memory stimulator. Simulated time advances as samples are consumed.

**Research prototype only.** The scores, thresholds, waveforms and limits are engineering test fixtures. No patient use, clinical efficacy, device compatibility or electrical safety has been validated. Keep the serial adapter on an isolated bench. See the [Phase 1 requirements](docs/PHASE1_ARCHITECTURE_SPEC.md) and [proposed hardware interface](docs/HARDWARE_INTERFACE_CONTRACT.md).

## Phase 4 · Packaging & Desktop App

智针脑康 bundles the Vue workstation and a PyInstaller bridge in a Tauri v2 desktop app. The app starts its own loopback service on a free port. **系统与硬件设置 → 运行环境与系统打包状态** shows the PID, endpoint and data directory. Stop the simulation before quitting or restarting the service.

On a prepared offline host, run `./scripts/build_macos_release.sh` for the macOS app and DMG or `.\scripts\build_windows_release.ps1` in PowerShell for the Windows MSI and NSIS installers. Outputs are under `clinical-console/src-tauri/target/release/bundle/`. See [Packaging and deployment](docs/PACKAGING_AND_DEPLOYMENT.md) for prerequisites, component checks, desktop data locations, backup and the simulation bench checklist. The browser workflow below remains available.

## Phase 2 · 智针脑康 workstation

The [Phase 2 console](docs/PHASE2_CLINICAL_CONSOLE_SPEC.md) runs the same sample-clocked simulations through a local Python bridge. Use fictional profiles only. The API permits cross-origin requests, has no authentication, and stores plain JSON and EEG data locally. Keep it on loopback. No physical device or external MetaBCI runtime is used.

### Start on macOS

1. Double-click `启动双模式后端桥.command` and leave its Terminal window open. Check [bridge health](http://127.0.0.1:8780/api/health).
2. Double-click `启动临床控制台.command` and open [the workstation](http://127.0.0.1:5173). Vite proxies `/api` to port 8780. The supplied `clinical-console/node_modules` is ready for offline use.
3. Select 演示患者 or create a simulated profile with **+**. Choose MI-FES or TEAS-Deqi, set the duration, then click **开始训练**. The bridge defaults to 60 seconds at real time. Try 12 seconds for MI-FES or 24 seconds for TEAS-Deqi. The bridge caps runs at one hour because the recorder retains raw chunks in memory.
4. Inspect **脑电信号与校准** for the last two seconds of EEG and **康复训练记录** for the selected profile. The 62.5 Hz display is decimated from 250 Hz acquisition. Impedance measurements are unavailable with synthetic EEG. Acupoint names are session annotations.

Equivalent commands from the repository root in two terminals follow.

```sh
# Terminal 1
PYTHONPATH=src /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 -m bci_tcm_rehab.bridge.server --host 127.0.0.1 --port 8780

# Terminal 2
/opt/homebrew/bin/npm --prefix clinical-console run dev
```

For a single-server setup, run `/opt/homebrew/bin/npm --prefix clinical-console run build` and open [the built console](http://127.0.0.1:8780/) with just the bridge running. Use `--no-static` for API-only operation. Leave the bridge address blank in **系统与硬件设置** for same-origin requests.

### Controls and recordings

Pause freezes the sample clock and stops simulated output. Resume never replays a partial train. An interrupted TEAS train skips its assessment and the next train respects the step limit from zero. **急停 E-Stop** ends the session and blocks new starts across both modes for the lifetime of the bridge until an operator ID is entered and **解除急停** succeeds. Clearing the latch refreshes the simulated heartbeat and leaves the old session terminated. Closing the browser does not stop a run. Use **停止** before closing the console and Ctrl+C in each terminal to shut down.

The bridge stores the archive in `recordings/patients.json` and session files in `recordings/<patient_id>/<session_id>/`. Archiving retains history. Use `--recordings PATH` to change the root. `GET /api/state` provides a snapshot, `GET /api/stream` emits SSE telemetry and `GET /api/sessions?patient_id=p_001` lists saved runs. For fast replay, send `"pace_realtime": false` in the [session start request](docs/PHASE2_CLINICAL_CONSOLE_SPEC.md#22-rest-api--sse-contract).

## Phase 1 CLI and full test suite

The native path needs NumPy and SciPy. The optional extras are `serial` for pyserial, `metabci` for the external runtime and `dev` for linting and type checks. Tests use unittest, temporary workspace directories and memory transports.

```sh
PY=/Library/Frameworks/Python.framework/Versions/3.11/bin/python3
export PYTHONDONTWRITEBYTECODE=1
PYTHONPATH=src "$PY" -m unittest discover -s tests -v
PYTHONPATH=src "$PY" -m bci_tcm_rehab.app.cli --mode mi_fes --duration-s 12 --output-dir /tmp/bci_tcm_smoke_mi
PYTHONPATH=src "$PY" -m bci_tcm_rehab.app.cli --mode teas_deqi --duration-s 18 --output-dir /tmp/bci_tcm_smoke_teas
```

Use `--config configs/default_system.json` to specify the checked-in defaults. Partial JSON objects inherit omitted fields. The loader rejects unknown keys, invalid timing, and limits above the built-in ceilings. The eight reference sites must remain present when expanding the montage to 16 or 32 channels. The default seed is 42. Run TEAS for 24 seconds to see repeated stimulation, habituation and the next waveform.

## Components

```mermaid
flowchart TD
    S[RehabOrchestrator] --> P[brainstim trial state machines]
    P -->|sample-indexed markers| A[brainflow BaseAmplifier]
    A --> R[RingBuffer and Marker]
    R --> W[MIWorker or DeqiWorker]
    W --> F[brainda causal notch and filter bank]
    F --> G[Quality and artifact gate]
    G --> M[CSP and LDA or ERD]
    G --> D[Deqi scores and discomfort guard]
    M --> C[FESController]
    D --> T[AcupointController]
    C --> I[SafetyInterlock]
    T --> I
    I --> H[StimulatorDriver]
    H -->|acknowledged mock command| A
    S --> L[SessionRecorder]
    I --> L
```

The default stream is 250 Hz, 50 samples per chunk, in Fz, FCz, C3, Cz, C4, CP3, CP4, Pz order. Arrays use channels × samples in µV. Each chunk carries absolute sample indices, increasing timestamps, a per-sample artifact mask and flagged leads. The orchestrator shortens reads at phase boundaries. It skips a train if the requested run would end before that train finishes.

### MetaBCI alignment

Native acquisition is pull-based. `recv` updates the ring, drains markers in the half-open sample interval and calls registered workers synchronously. Workers expose start/pre, put/consume and stop/post hooks. This preserves deterministic ordering and backpressure. No child process or network is needed for the demos.

The optional [bridge](src/bci_tcm_rehab/brainflow/metabci_bridge.py) provides detection via `available()` and import verification via `require_metabci()`. Wrap a connected external source with `MetaBCIAmplifier` or register a `MetaBCIWorker` around a running external queue. The caller owns external runtime startup and shutdown. Supply event codes for named native markers. Each forwarded chunk is one batch. External row format is samples × (channels + trigger), with volts by default. See upstream [amplifier dispatch](https://github.com/TBC-TJU/MetaBCI/blob/master/metabci/brainflow/amplifiers.py) and [worker interface](https://github.com/TBC-TJU/MetaBCI/blob/master/metabci/brainflow/workers.py).

### Online signal processing

Marked pulse samples and nonfinite inputs are replaced by the last accepted sample, initially zero. Filter state persists across reads and phases. A 50 Hz Q=30 notch feeds fourth-order Butterworth SOS branches for 4–8, 8–13, 13–30 and 30–45 Hz. All use forward `sosfilt`. Signal quality is evaluated on available data only. A lead fault, pulse mask, saturation, dropout or nonfinite input invalidates the affected decision phase. Only completed trailing windows enter spectral estimation.

* **MI–FES** runs rest (2 s), cue (0.6 s), imagery (2 s), feedback (default 1 s) and ITI (0.6 s). Rest establishes reference mu and beta powers. Each trailing second of imagery gives a mean log-power drop on contralateral C3 or C4. The fallback maps drop to confidence with a logistic function centered at 0.85. For supervised use, call `MIIntentDecoder.fit(X_trials, y_labels)` on identically filtered trials with rest 0 and imagery 1. Shrunk normalized covariance matrices yield extreme generalized eigenvectors. Regularized LDA uses log relative variances. `predict` returns class labels and `update` applies online dwell. Three consecutive hits at confidence ≥0.7 confirm intent. Feedback emits a symmetric train with a two-second cooldown measured from train end.
* **TEAS–Deqi** starts with a five-second baseline, configurable to 60 seconds. Each cycle has a train (default 1 s), post-train evaluation (1.6 s) and rest (0.4 s). Welch spectra use up to one second per segment. Coherence uses overlapping half-second segments on Fz–Pz, FCz–CP3, FCz–CP4 and C3–C4. The index weights clipped frontal theta gain, sensorimotor mu change, alpha/low-beta and entropy balance, and increased coherence by 0.35, 0.30, 0.15 and 0.20. The 30–45 Hz surge and amplitude guard takes priority over the index.
* Below 0.35, the next setpoint rises by 0.5 mA. From 0.35 to below 0.65, it rises by 0.25 mA. At or above 0.65, 守气 holds the setpoint and waveform. Two values below 0.45 after an optimal score within six valid assessments trigger waveform adaptation. Discomfort ≥0.7 reduces the next setpoint by 25% and inhibits an increase for one additional evaluation. Poor quality pauses output. These are heuristic simulation rules.

### Audit and replay data

Each invocation prints a unique UTC-stamped directory under the requested root. `session_meta.json` contains the terminal state, configuration, seed, and counts. `events.jsonl` records phase transitions, calibration, decisions, commands and stops. `telemetry.jsonl` records half-open sample ranges, quality, blanked counts and interlock status. Load `eeg_snapshot.npz` with `numpy.load(path, allow_pickle=False)` to read raw `data`, `timestamps`, `artifact`, `channels` and `fs`. The recorder keeps raw chunks in memory until shutdown. Session size therefore scales with duration.

### Hardware boundary

The UltraMicro driver accepts fragmented laboratory packets via `feed` and emits complete packets via `recv`. The stimulator uses sequence-matched ACKs and CRC16-CCITT. Only `SafetyInterlock.submit` issues trains. A real-time watchdog runs independently of acquisition unless the mock path explicitly provides a simulation clock. A blocked process or broken serial link can prevent a software stop from reaching a device. Independent device-side shutdown and protocol validation remain prerequisites for bench integration.
