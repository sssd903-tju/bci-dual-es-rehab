# Phase 2 Architecture & Clinical Console Specification

**Objective**: Upgrade `bci_tcm_rehab` from a CLI-only Phase 1 core into a complete **two-tier clinical workstation architecture** modeled after the **知行康伴** (`脑机接口神经康复训练游戏设计、系统实现与临床验证`) system architecture and clinical UI design system:
1. **Python Real-Time Bridge Server** (`src/bci_tcm_rehab/bridge/`): wraps our existing Phase 1 `RehabOrchestrator`, `SafetyInterlock`, `SessionRecorder`, and MetaBCI-aligned `brainflow`/`brainda` pipeline with a zero-extra-dependency HTTP REST + Server-Sent Events (SSE) live server, patient archive store, and subject-scoped session history.
2. **Vue 3 + TypeScript Clinical Workstation** (`clinical-console/`): adopts the exact clinical design tokens, two-column navigation rail + patient archive shell, live instrument bar, dual-mode control deck (`MI-FES` & `TEAS-Deqi`), real-time 8-channel EEG waveform monitor, Deqi/intent trend chart, session history, and hardware/safety settings.
3. **One-Click macOS Launchers**: `启动双模式后端桥.command` and `启动临床控制台.command`.

---

## 1. Hard Constraints & Preservation Rules

- **Do NOT break Phase 1**: All 33 existing unit tests in `tests/` MUST continue to pass without weakening any safety, causality, or protocol checks.
- **Python Backend Dependencies**: Use ONLY Python 3.11 stdlib (`http.server`, `threading`, `queue`, `json`, `pathlib`, `time`, `uuid`, `urllib.parse`) + `numpy` + `scipy` + existing `bci_tcm_rehab` modules. Do NOT require `fastapi`, `uvicorn`, or `websockets`.
- **Frontend Dependencies**: `clinical-console/node_modules` is ALREADY installed (`vue`, `lucide-vue-next`, `vite`, `typescript`, `vue-tsc`). Do NOT run `npm install` or access the network.
- **Sandbox Rules**: Codex sandbox blocks binding TCP loopback ports (`127.0.0.1`). Therefore, unit tests for `bridge/` MUST test `BridgeController` / `PatientStore` / HTTP handler logic via in-memory request/response or direct controller methods (zero socket binding in `tests/`). Live localhost integration will be verified independently on the host after Codex finishes.

---

## 2. Backend Bridge Layer (`src/bci_tcm_rehab/bridge/`)

Create the following modules:

```text
src/bci_tcm_rehab/bridge/
├── __init__.py
├── patient_store.py      # Thread-safe JSON patient archive (recordings/patients.json) with default demo patient, create/update/archive
├── service.py            # BridgeService managing live real-time paced (or fast) dual-mode sessions, telemetry ring/SSE fan-out, pause/resume/stop, latched E-Stop, and subject-scoped recordings/<patient_id>/<session_id>/
└── server.py             # ThreadingHTTPServer exposing REST API + SSE /api/stream + CORS + optional static serving of clinical-console/dist/, runnable via `python3 -m bci_tcm_rehab.bridge.server`
```

### 2.1 Patient Archive Schema (`PatientProfile`)
Mirrors `知行康伴`'s clinical patient archive, extended with TCM stroke-rehab fields:
- `id: str` (e.g. `"p_001"`)
- `name: str`
- `affected_side: Literal["left", "right"]`
- `fma_ue: float | None` (Fugl-Meyer Upper Extremity, 0–66)
- `mas: str` (`""`, `"0"`, `"1"`, `"1+"`, `"2"`, `"3"`, `"4"`)
- `tcm_syndrome: str` (e.g. `"气虚血瘀证"`, `"风痰阻络证"`, `"肝阳上亢证"`, `""`)
- `acupoint_preset: list[str]` (e.g. `["合谷 LI4", "曲池 LI11", "内关 PC6"]`)
- `notes: str`
- `archived: bool`
- `created_at: str` (ISO UTC)

### 2.2 REST API & SSE Contract
All JSON responses use `application/json; charset=utf-8` with CORS headers (`Access-Control-Allow-Origin: *`, `GET, POST, PATCH, OPTIONS`).

- `GET /api/health` -> `{"ok": true, "service": "bci_tcm_bridge", "version": "0.2.0"}`
- `GET /api/state` -> full snapshot:
  - `engine`: `{running, paused, mode ("mi_fes"|"teas_deqi"), state, phase, session_id, patient_id, patient_name, elapsed_s, duration_s, sample_index, trains_delivered}`
  - `hardware`: `{eeg_connected, eeg_source ("synthetic"|"ultramicro"), sample_rate, channels, bad_channels, stimulator_connected, stimulator_mode, watchdog_ok, estop_latched, estop_reason}`
  - `mi_fes`: `{intent_active, confidence, threshold, consecutive_hits, required_hits, target_side, fes_channel, fes_active, cooldown_remaining_s, last_command}`
  - `teas_deqi`: `{baseline_ready, baseline_progress, deqi_index, deqi_state, sub_scores: {theta_engagement, somatosensory_mu_mod, spectral_balance, functional_connectivity}, discomfort_score, current_ma, waveform, action, acupoints, evaluations_count}`
  - `eeg_frame`: `{channels: list[str], sample_rate: float, timestamps: list[float], samples_uv: list[list[float]]}` (latest ~2 s downsampled to ~50–62.5 Hz for crisp 60 fps canvas rendering without bloating JSON)
  - `safety_limits`: `{mi_fes: {...}, teas_deqi: {...}}` (from `SystemConfig` / `SafetyInterlock`)
- `GET /api/patients` -> `{"patients": [...]}`
- `POST /api/patients` -> create patient (`name`, `affected_side`, optional `fma_ue`, `mas`, `tcm_syndrome`, `acupoint_preset`, `notes`) -> `201`
- `PATCH /api/patients/<patient_id>` -> update/archive patient -> `200`
- `POST /api/session/start` -> body:
  `{patient_id, mode ("mi_fes"|"teas_deqi"), duration_s (default 60), pace_realtime (default true), target_side ("left"|"right"), acupoints?: list[str], seed?: int}`
  - Starts background thread running our real Phase 1 `RehabOrchestrator` chunk-by-chunk (paced at real-time 0.2 s per 50-sample chunk when `pace_realtime=True`, or unpaced for tests).
  - Respects `pause` / `resume` / `stop` / `estop` cleanly between chunks!
  - Saves session artifacts under `recordings/<patient_id>/<session_id>/` and appends patient metadata to `session_meta.json`.
- `POST /api/session/pause`, `POST /api/session/resume`, `POST /api/session/stop`
- `POST /api/safety/estop` -> body `{"reason": "..."}` -> immediately triggers `SafetyInterlock.trigger_estop(...)`, stops active output, latches E-Stop, emits SSE frame.
- `POST /api/safety/clear_estop` -> body `{"operator_id": "..."}` -> calls `clear_estop(operator_id)` and refreshes heartbeat.
- `GET /api/sessions?patient_id=<optional>` -> list completed/recorded sessions sorted newest-first with summary stats (mode, duration, trains, mean/peak Deqi or MI hits, state).
- `GET /api/stream` -> `text/event-stream` pushing `event: telemetry\ndata: <json>\n\n` whenever a chunk/state update occurs (plus keepalive comment every 5 s).

---

## 3. Clinical Workstation Frontend (`clinical-console/`)

### 3.1 Exact Clinical Design System (`src/styles/clinical.css`)
Adopt the exact visual language of `知行康伴`:
- **Color Tokens**:
  - `--bg: #F6F7F9`, `--rail: #FAFAFB`, `--surface: #FFFFFF`, `--surface-subtle: #F3F5F8`, `--surface-hover: #edf2f7`
  - `--ink: #0f2236`, `--ink-secondary: #33465c`, `--muted: #52677d`
  - `--line: #E3E8EF`, `--line-strong: #CBD5E1`
  - `--primary: #0F4C81`, `--primary-hover: #0B3B66`, `--primary-soft: #EDF4FA`
  - `--teal: #0F766E`, `--teal-soft: #e6f5f2`
  - `--amber: #B45309`, `--amber-soft: #fef6e7`
  - `--danger: #B91C1C`, `--danger-soft: #fee2e2`
- **Typography**: `"PingFang SC", "SF Pro Text", -apple-system, BlinkMacSystemFont, "Noto Sans CJK SC", sans-serif`, `14px` base, `.tabular { font-variant-numeric: tabular-nums; }`.
- **Shell Layout**: `grid-template-columns: clamp(208px, 17vw, 244px) minmax(0, 1fr); height: 100vh; overflow: hidden;`
- **Visual Discipline**: Clean light medical workstation surface, crisp 1px borders (`var(--line)`), subtle soft badges, zero dark-neon clutter, zero overlapping text.

### 3.2 Directory Structure (`clinical-console/`)
```text
clinical-console/
├── index.html
├── package.json                  # (Already created & installed)
├── tsconfig.json
├── vite.config.ts                # Dev server on port 5173, proxy /api -> http://127.0.0.1:8780
└── src/
    ├── main.ts
    ├── env.d.ts
    ├── App.vue                   # Two-column clinical shell: Brand ("智针脑康" · 中西医双模式工作台), 4 nav tabs, Patient Archive (create/edit/archive + active session banner), bottom link status
    ├── styles/
    │   └── clinical.css          # Complete clinical design tokens & component styles
    ├── types/
    │   └── protocol.ts           # TypeScript interfaces matching /api/state, PatientProfile, SessionSummary, SafetyLimits
    ├── services/
    │   └── consoleStore.ts       # Reactive Vue store + REST client + auto-reconnecting SSE EventSource + rolling trend buffers
    ├── components/
    │   ├── LiveLinkPanel.vue     # Top instrument bar (超微脑电流 / 250 Hz / 双模式刺激器 / 安全互锁看门狗 + 一键红色急停 E-Stop / 解除急停)
    │   ├── EegWaveformCanvas.vue # Real-time 8-channel EEG trace canvas (Fz..Pz) with per-channel quality pill
    │   ├── DeqiGaugePanel.vue    # Mode B: Deqi Index D(t) badge + 4 sub-score bars (额中线θ, 体感μ调制, 频谱平衡, 功能连接) + EMG/不适度防护条 + 当前波形/电流状态
    │   └── TrendChart.vue        # Clean SVG real-time dual-series trend chart (Mode A: MI confidence + threshold; Mode B: Deqi D(t) + stimulation mA)
    └── views/
        ├── SessionControlView.vue    # Tab 1: 双模式控制台 (LiveLinkPanel, MI-FES / TEAS-Deqi segmented switch, parameter config, Start/Pause/Stop, phase stepper, live Mode A/B card + TrendChart + event feed)
        ├── SignalCalibrationView.vue # Tab 2: 脑电信号与校准 (EegWaveformCanvas, 8-channel impedance/lead status grid, artifact blanking stats, baseline/decoder status)
        ├── ClinicalHistoryView.vue   # Tab 3: 康复训练记录 (patient-filtered session table, KPI summary cards, selected session detail)
        └── ConsoleSettingsView.vue   # Tab 4: 系统与硬件设置 (bridge URL, MI-FES vs TEAS-Deqi medical safety hard-limits comparison table, MetaBCI & hardware contract summary)
```

---

## 4. One-Click macOS Launchers

Create executable `.command` scripts at repo root (with `chmod +x`):
- `启动双模式后端桥.command`: starts `/Library/Frameworks/Python.framework/Versions/3.11/bin/python3 -m bci_tcm_rehab.bridge.server --host 127.0.0.1 --port 8780`
- `启动临床控制台.command`: starts `npm run dev` inside `clinical-console/` (and prints `http://127.0.0.1:5173`)

---

## 5. Acceptance Gates

Before finishing, verify all of the following:
1. `PYTHONPATH=src /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 -m unittest discover -s tests -v` passes **100%** (including all 33 Phase 1 tests + new `tests/test_bridge_service.py` covering `PatientStore`, `BridgeService` dual-mode lifecycle, pause/resume/stop, latched E-Stop, and REST JSON serialization without binding sockets).
2. `/opt/homebrew/bin/npm --prefix clinical-console run build` passes with **zero** TypeScript (`vue-tsc --noEmit`) or Vite build errors and produces `clinical-console/dist/index.html`.
3. Update `README.md` with clear Phase 2 backend bridge + clinical console startup instructions.
4. No git commits; no stray temp files in workspace.
