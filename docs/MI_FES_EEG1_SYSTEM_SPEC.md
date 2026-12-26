# Clean-Slate Specification: MI-FES (运动想象 → 肌肉电刺激 → 提取 EEG1) System with 3D Rigged Hand & Clinical Console

**Project**: 中西医融合的脑机驱动双模式电刺激卒中康复系统 — 主动治疗主干与模块 I（`EEG0 → 运动想象 → 肌肉电刺激 → 提取 EEG1`）
**Architecture Reference**: Modeled directly on the `知行康伴` (`eeg-bridge/` + `clinical-console/`) two-tier clinical workstation architecture and light medical design system, aligned with our finalized three-arm framework (`docs/TECHNICAL_ROADMAP_AND_COLLABORATION.md`) and hardware protocol (`docs/HARDWARE_INTERFACE_CONTRACT.md`).

---

## 1. Hard Constraints & Staged Assets

- **Python**: `/Library/Frameworks/Python.framework/Versions/3.11/bin/python3` (`numpy`, `scipy`, optional `pyserial`, Python 3.11 stdlib only — zero `fastapi`/`uvicorn`/`metabci` hard imports).
- **Frontend**: `clinical-console/node_modules` is ALREADY installed (`vue`, `lucide-vue-next`, `three`, `@types/three`, `vite`, `@vitejs/plugin-vue`, `typescript`, `vue-tsc`). **Do NOT run `npm install`.**
- **Reused 3D Hand Models (ALREADY staged)**:
  - `clinical-console/public/models/hand_l.glb` (132 KB, 28-node rigged left hand skeleton)
  - `clinical-console/public/models/hand_r.glb` (132 KB, 28-node rigged right hand skeleton)
  - `clinical-console/public/models/LICENSE-MIT-godot-xr-tools.txt`
  - Bone names (suffix `_L` / `_R`): `Wrist`, `Palm`, `Thumb_{Metacarpal,Proximal,Distal,Tip}`, `{Index,Middle,Ring,Little}_{Metacarpal,Proximal,Intermediate,Distal,Tip}`.
- **Preserve Existing Docs**: Do NOT overwrite `docs/TECHNICAL_ROADMAP_AND_COLLABORATION.md`, `docs/HARDWARE_INTERFACE_CONTRACT.md`, `docs/figures/`, or `scripts/generate_architecture_figures.py`.
- **Sandbox Rules**: Do NOT bind loopback sockets inside `tests/`. Test HTTP/SSE/service logic in-memory. Do NOT create git commits.

---

## 2. Target Repository Layout (Clean Slate)

```text
.
├── README.md
├── pyproject.toml
├── 启动信号解码桥.command
├── 启动临床控制台.command
├── eeg-bridge/
│   ├── configs/
│   │   └── mi_fes_default.json           # 8-ch montage, 5 gestures & FES channel mappings, safety ceilings
│   ├── eeg_bridge/
│   │   ├── __init__.py
│   │   ├── types.py                      # Gestures, ProtocolArm, BlockPhase, EEG0Baseline, EEG1Handoff, IntentResult, FESCommand, SafetyStatus
│   │   ├── config.py                     # Typed config loader & validator
│   │   ├── gestures.py                   # 5 stroke-rehab gesture definitions (hand_open, full_grasp, pinch_grip, wrist_extension, tripod_grasp) + FES muscle channel mapping
│   │   ├── brainflow.py                  # MetaBCI-aligned BaseAmplifier, RingBuffer, Marker, UltraMicroEEG packet parser, SyntheticMIEEG (gesture-specific ERD + 50Hz + stim artifact)
│   │   ├── dsp.py                        # Strictly causal SOS 50Hz notch + mu(8-13)/beta(13-30)/theta(4-8)/emg(30-45) filterbank with persistent zi (ZERO future leakage) + artifact blanking & quality gate
│   │   ├── decoder.py                    # Regularized CSP+LDA (with fit/cross_val/save/load) + zero-calibration contralateral mu/beta ERD fallback + dwell-time hysteresis (k windows >= tau_mi)
│   │   ├── eeg_checkpoint.py             # EEG0 (Pre resting baseline) & EEG1 (Post-MI-FES resting + task summary) extractor -> outputs eeg1_handoff.json for downstream Mode B / Arm C
│   │   ├── stimulator.py                 # CRC16-CCITT binary protocol (matching HARDWARE_INTERFACE_CONTRACT.md), SafetyInterlock (25mA/400us/50Hz/10uC/watchdog/latched E-Stop), Mock & Serial drivers
│   │   ├── modes/
│   │   │   ├── __init__.py
│   │   │   ├── base.py                   # RehabModePlugin protocol so teammate's Mode B plugs in cleanly
│   │   │   └── teas_deqi_contract.py     # Explicit typed handoff contract showing how Mode B consumes EEG1Handoff
│   │   ├── patient_store.py              # Patient archive (name, affected_side, fma_ue, mas, tcm_syndrome, default_gesture, notes, archived)
│   │   ├── session_engine.py             # Orchestrates EEG0 Pre-Baseline -> N trials of MI-FES (rest->cue->imagery->feedback->iti) -> EEG1 Post-Checkpoint -> saves recordings/<patient_id>/<session_id>/
│   │   └── server.py                     # ThreadingHTTPServer REST + SSE /api/stream + static clinical-console/dist/
│   └── tests/
│       ├── __init__.py
│       ├── test_dsp_causality.py         # Prefix invariance max_abs_diff < 1e-10 & 0.0 future leakage
│       ├── test_mi_decoder_and_gestures.py # 5 gestures mapping, CSP+LDA calibration & CV, ERD fallback, dwell hysteresis, dropout guard
│       ├── test_stimulator_safety.py     # CRC16 vectors, 25mA/400us/10uC ceilings, watchdog, latched E-Stop
│       └── test_eeg0_mifes_eeg1_e2e.py   # Full EEG0 -> MI-FES -> EEG1 extraction, eeg1_handoff.json schema, pause/resume/estop, REST/SSE in-memory tests
└── clinical-console/
    ├── index.html
    ├── package.json                      # (Already installed)
    ├── tsconfig.json
    ├── vite.config.ts                    # Port 5173, proxy /api -> http://127.0.0.1:8780
    ├── public/models/                    # (Already staged: hand_l.glb, hand_r.glb)
    └── src/
        ├── main.ts
        ├── env.d.ts
        ├── App.vue                       # 知行康伴-style 2-column shell: Brand + 5 nav tabs (训练控制台/信号监测/个体校准/训练记录/系统设置) + Patient Archive + live session bar
        ├── styles/
        │   └── clinical.css              # Exact 知行康伴 light clinical palette (#F6F7F9/#FAFAFB/#FFFFFF/#0F4C81/#0F766E/#B45309/#B91C1C), PingFang SC, tabular-nums
        ├── types/
        │   └── protocol.ts               # All TS types matching eeg-bridge API + GestureId + EEG0/EEG1 handoff schemas
        ├── services/
        │   ├── consoleStore.ts           # Reactive store, REST client, auto-reconnecting SSE, rolling trend buffers
        │   └── handPoses.ts              # Anatomical joint-angle definitions (radians) for all 5 gestures + rest + smooth slerp/lerp pose solver for hand_l.glb / hand_r.glb
        ├── components/
        │   ├── StartupSplash.vue         # Brief skippable clinical brand entrance
        │   ├── LiveLinkPanel.vue         # Top instrument bar (超微脑电流 / 250 Hz / FES刺激器 / 安全互锁看门狗 + 红色急停 E-Stop)
        │   ├── Hand3DStage.vue           # Three.js interactive 3D rigged hand stage loading /models/hand_l.glb or hand_r.glb, orbit drag, gesture preview, real-time MI confidence micro-motion & FES full execution + muscle target overlay
        │   ├── EegScope.vue              # High-DPI 8-channel real-time EEG oscilloscope with ±50/±100/±200 µV scale & freeze
        │   ├── CorticalTopoMap.vue       # 10-20 8-ch scalp map highlighting contralateral sensorimotor C3/C4 ERD
        │   ├── StimWaveformScope.vue     # High-DPI biphasic charge-balanced FES pulse oscilloscope + µC safety bar
        │   ├── TrendChart.vue            # Clean SVG real-time MI confidence + threshold τ_mi trend chart
        │   └── Eeg1ReportDialog.vue      # Modal/drawer showing EEG0 vs EEG1 comparison, contralateral ERD, fatigue slope, and JSON handoff preview for Mode B
        └── views/
            ├── SessionControlView.vue    # Tab 1: 训练控制台 (Protocol arm selector Arm A/Arm C-Block1, 5-gesture selector synced with Hand3DStage, FES params, EEG0->MI-FES->EEG1 progress stepper, live MI dial, StimWaveformScope, TrendChart, event feed)
            ├── SignalMonitorView.vue     # Tab 2: 信号监测 (EegScope + CorticalTopoMap + 8-ch impedance/lead cards + artifact blanking)
            ├── CalibrationView.vue       # Tab 3: 个体校准 (Run gesture-specific CSP+LDA calibration, view CV accuracy, ERD contrast, save/load patient model)
            ├── ClinicalHistoryView.vue   # Tab 4: 训练记录 (Patient-filtered session table with arm badge, gesture, hit rate, EEG1 status + button to open Eeg1ReportDialog)
            └── ConsoleSettingsView.vue   # Tab 5: 系统设置 (Bridge URL, FES hard safety ceilings table, Mode B plugin handoff contract summary)
```

---

## 3. Core Technical Requirements

### 3.1 Five Stroke-Rehabilitation Gestures (`gestures.py` & `handPoses.ts`)
Each gesture has a clean clinical ID, Chinese name, target muscle group, FES channel (1–5), default safe FES parameters (within 25 mA / 400 µs / 50 Hz / 10 µC), and a distinct, anatomically realistic 3D hand pose in `handPoses.ts`:
1. `hand_open` — **手掌张开（伸指）** · CH1 · 指总伸肌 (EDC) — all 5 fingers fully extended & gently abducted.
2. `full_grasp` — **全掌抓握（握拳）** · CH2 · 指浅/深屈肌 (FDS/FDP) — all 4 fingers curled into palm, thumb opposed across index/middle.
3. `pinch_grip` — **拇食指对捏** · CH3 · 大鱼际 + 拇/食指屈肌 — thumb & index fingertips meeting in precision pinch, middle/ring/little relaxed semi-flexed.
4. `wrist_extension` — **腕背伸** · CH4 · 桡/尺侧腕伸肌 (ECR/ECU) — wrist dorsiflexed (`Wrist` bone extension) with relaxed fingers.
5. `tripod_grasp` — **三指抓握** · CH5 · 拇/食/中指协同肌群 — thumb, index, and middle forming three-jaw chuck grip, ring/little curled loosely.

### 3.2 Three.js Rigged 3D Hand (`Hand3DStage.vue`)
- Loads `/models/hand_l.glb` when `side === 'left'` and `/models/hand_r.glb` when `side === 'right'` using `GLTFLoader` from `three/examples/jsm/loaders/GLTFLoader.js` (and `OrbitControls` from `three/examples/jsm/controls/OrbitControls.js` with damping + reset-camera button).
- Uses clean clinical studio lighting (soft neutral hemisphere + key directional + rim light on a crisp `#F8FAFC` light medical canvas — NO dark neon!).
- Applies clean smooth medical skin/anatomical matte material (`MeshStandardMaterial`, warm porcelain-neutral tone or subtle translucent clinical highlight when FES triggers).
- **Correct Bone Axis Care**: Store each bone's rest `Quaternion` from the loaded GLB on load, then apply relative local Euler offsets cleanly (verified so fingers curl naturally toward the palm, never hyperextending backwards!).
- **Interactive Preview & Live Closed-Loop Binding**:
  - When session is idle: clicking any of the 5 gesture buttons immediately animates the 3D hand into that gesture so therapist & patient can preview the exact target movement; include a small "预览动作 / 还原静息" toggle.
  - When session is running:
    - `pre_resting (EEG0)` / `rest` / `iti` / `post_resting (EEG1)` → smooth return to neutral relaxed pose;
    - `cue` → gentle 35% preview of target gesture + cue badge;
    - `imagery` → live progressive blend `0%..55%` driven by `mi.confidence`;
    - `feedback (FES active)` → full `100%` target gesture execution with active teal/navy status pill and target muscle label.
- Graceful WebGL fallback: if WebGL context is unavailable (e.g., headless test), render a clean informative fallback card without throwing uncaught exceptions.

### 3.3 `EEG0 → MI-FES → 提取 EEG1` Session Lifecycle & Handoff Schema
Every training session follows this deterministic clinical pipeline:
1. **`pre_resting` (`EEG0` 基线采集)** (default 4 s in quick demo, configurable up to 180 s):
   - Extracts per-channel baseline bandpowers ($\theta$ 4–8, $\mu$ 8–13, $\beta$ 13–30, EMG 30–45 Hz), bilateral sensorimotor symmetry index (BSI), and signal quality.
2. **`mi_fes_trials` (N 次运动想象 → FES 试次)** (`rest` → `cue` → `imagery` → `feedback` → `iti`):
   - Strictly causal online DSP (`sosfilt` with preserved `zi`, zero future leakage).
   - Decodes contralateral sensorimotor ERD or calibrated CSP+LDA; applies dwell-time hysteresis ($k$ consecutive hits $\ge \tau_{\text{mi}}$) and refractory cooldown before submitting biphasic FES command through `SafetyInterlock`.
   - Tracks per-trial hit/miss, ERD depth, trigger latency, FES train count, and EMG tension.
3. **`post_resting` (`EEG1` 提取检查窗)** (default 4 s in quick demo, configurable up to 180 s):
   - Extracts post-MI-FES resting EEG features and compiles **`EEG1Handoff`** saved to `recordings/<patient_id>/<session_id>/eeg1_handoff.json`:
     - `schema_version`: `"eeg1_handoff.v1"`
     - `patient_id`, `session_id`, `protocol_arm` (`"arm_a_active"` | `"arm_c_block1_active"`), `gesture_id`, `affected_side`
     - `eeg0_summary` & `eeg1_summary` (bandpowers, BSI, quality)
     - `mi_fes_metrics`: `{trials_total, trials_triggered, trigger_rate, mean_erd_db, mean_confidence, fatigue_slope, emg_tension_ratio, trains_delivered}`
     - `delta_eeg1_minus_eeg0`: `{contralateral_mu_change_db, bilateral_symmetry_delta, emg_change_ratio}`
     - `downstream_teas_hint`: `{central_drive_level ("low"|"moderate"|"high"), emg_tension_alert (bool), suggested_next_strategy ("facilitate_dense_disperse"|"relax_conservative"|"rest_first"), note}`

### 3.4 Launchers
Create executable macOS `.command` launchers at repo root:
- `启动信号解码桥.command` (runs `eeg-bridge` on `http://127.0.0.1:8780`)
- `启动临床控制台.command` (runs `clinical-console` Vite dev server on `http://127.0.0.1:5173`)

---

## 4. Quantitative Acceptance Gates

1. `PYTHONPATH=eeg-bridge /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 -m unittest discover -s eeg-bridge/tests -v` passes **100%** (zero skipped/failing), including `max_abs_diff < 1e-10` and `future_leakage == 0.0`.
2. `/opt/homebrew/bin/npm --prefix clinical-console run build` passes with **zero** TypeScript (`vue-tsc --noEmit`) or Vite build errors.
3. `clinical-console/dist/models/hand_l.glb` and `hand_r.glb` are bundled cleanly in the production output.
4. No `npm install`, no git commits, no stray temp files in workspace.
