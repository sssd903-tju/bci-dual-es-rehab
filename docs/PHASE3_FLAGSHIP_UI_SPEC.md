# Phase 3 Flagship Clinical Workstation UI Specification

**Objective**: Unleash top-tier frontend craftsmanship in `clinical-console/` to elevate the **智针脑康（中西医融合双模式脑控电刺激卒中康复系统）** clinical workstation from a minimal prototype into a **flagship, medical-device-grade interactive interface**, while staying 100% faithful to the **知行康伴** light medical workstation visual system (`#F6F7F9` / `#FAFAFB` / `#FFFFFF` / `#0F4C81` / `#0F766E` / `#B45309` / `#B91C1C`, `PingFang SC` + `tabular-nums`, crisp 1px borders, generous breathing room, zero dark-neon clutter).

---

## 1. Hard Constraints

- **Zero backend breakage**: Do NOT modify `src/bci_tcm_rehab/` Python core or break any of the 43 passing unit tests (unless adding purely additive, backward-compatible fields — actually the existing `/api/state` and `/api/stream` payload already provides everything needed: `engine`, `hardware`, `mi_fes`, `teas_deqi`, `eeg_frame`, `safety_limits`!). Keep backend untouched unless strictly needed.
- **Offline dependencies only**: Use ONLY already-installed packages in `clinical-console/node_modules` (`vue`, `lucide-vue-next`, `vite`, `typescript`, `vue-tsc`) + native SVG / HTML5 Canvas / CSS animations. Do NOT run `npm install`.
- **Visual Hygiene**:
  - Maintain crisp, scannable clinical hierarchy — NO text overlap, NO clipped labels, NO overcrowded cards, NO horizontal overflow at 1280×800 and 1440×900 viewports.
  - All numbers and live telemetry MUST use `font-variant-numeric: tabular-nums`.
  - Smooth, restrained medical-grade transitions (`180ms–320ms ease-out`); respect `prefers-reduced-motion`.

---

## 2. Flagship Interactive Components to Build (`clinical-console/src/components/`)

### 2.1 `StartupSplash.vue` (Brief Clinical Entrance)
- Inspired by `知行康伴`'s `StartupSplash.vue`: subtle, refined 900 ms light-surface clinical splash with a custom geometric SVG emblem (fusing a cortical wave crest + TCM meridian pulse dot), title `智针脑康`, subtitle `中西医融合双模式脑控电刺激卒中康复工作台`, auto-fades cleanly and is immediately dismissible on click/key.

### 2.2 `CorticalTopoMap.vue` (Interactive 10-20 Scalp Topographic & Connectivity Map)
- Clean, anatomically proportioned clinical SVG head view (nose triangle at top, ears left/right, dashed central sulcus & midline guides) showing all **8 electrodes (`Fz`, `FCz`, `C3`, `Cz`, `C4`, `CP3`, `CP4`, `Pz`)**.
- **Real-time data binding** from `eeg_frame`, `hardware.bad_channels`, `mi_fes`, and `teas_deqi`:
  - Computes per-channel live RMS amplitude from `eeg_frame.samples_uv` to modulate subtle electrode halo intensity.
  - **Mode A (`mi_fes`)**: highlights contralateral target sensorimotor cortex (`C3` for right affected side, `C4` for left affected side) with an active clinical navy/teal focus ring that intensifies as `mi_fes.confidence` approaches/crosses `threshold`.
  - **Mode B (`teas_deqi`)**: highlights frontal-midline (`Fz`, `FCz`, `Cz`) proportional to `theta_engagement`, sensorimotor (`C3`, `Cz`, `C4`, `CP3`, `CP4`) proportional to `somatosensory_mu_mod`, and renders **4 curved functional connectivity arcs** (`Fz–Pz`, `FCz–CP3`, `FCz–CP4`, `C3–C4`) whose opacity and stroke width animate smoothly with `functional_connectivity`!
  - Bad channels render with a clear `--danger` ring and badge.
  - Interactive electrode hover/selection displays a compact readout strip (`通道`, `实时 RMS µV`, `功能区`, `状态`).

### 2.3 `AcupointAnatomyPanel.vue` (Interactive Upper-Limb Muscle & TCM Meridian/Acupoint Map)
- Bespoke, clean clinical vector SVG depicting the **target upper limb** (mirrors left/right based on `target_side`) with dual-mode visualization:
  - **Mode A (`mi_fes`)**: highlights forearm wrist-extensor / grasp motor point + electrode pad pair; when `mi_fes.fes_active` is true, animates soft biphasic pulse ripples along the muscle belly and displays live output (`mA · Hz · µs`).
  - **Mode B (`teas_deqi`)**: renders a clean TCM meridian line along the arm/hand/leg reference with **interactive clickable acupoint nodes** (`合谷 LI4`, `曲池 LI11`, `内关 PC6`, `外关 TE5`, `手三里 LI10`, `足三里 ST36`).
    - When not running (`!live`), clinicians can **click acupoint nodes directly on the anatomy map** to toggle them into/out of the active prescription (synced bidirectionally with the prescription chips/input!).
    - When running, selected acupoints show gentle teal pulsing resonance rings during `acupoint_stim` and a warm golden-teal "守气" aura when `deqi_state === 'optimal_deqi'`.

### 2.4 `StimWaveformScope.vue` (Real-Time Biphasic Charge-Balanced Oscilloscope)
- High-DPI HTML5 `<canvas>` oscilloscope rendering the **actual commanded biphasic symmetric stimulation waveform** with smooth horizontal sweep:
  - Accurately depicts positive-then-negative charge-balanced rectangular pulses, linear ramp-up/ramp-down envelopes, and distinct patterns for:
    - `MI-FES` continuous pulse train
    - `TEAS` `continuous_low_2hz` (sparse pulses), `continuous_high_100hz` (dense pulses), `dense_disperse_2_100hz` (疏密波 visibly alternating dense and sparse packets), and `intermittent` (断续波 burst + rest gap).
  - Includes a crisp **Charge-per-Phase Safety Margin Bar** (`Q = I_mA × PW_µs / 1000` µC vs mode ceiling `10 µC` / `5 µC`) and active/standby status indicator.

### 2.5 Upgraded `DeqiGaugePanel.vue` (Radial Arc Gauge + 4-Axis Neurophysiological Radar)
- Combines:
  1. **270° Precision Radial Arc Gauge** for `D(t)` (`0.00` – `1.00`) with clinical zone ticks (`0.35`, `0.65`), dynamic state color (`--muted` / `--primary` / `--teal` / `--amber` / `--danger`), and state pill (`阈下探索` / `接近得气` / `守气维持` / `适应换波` / `过刺激衰减`).
  2. **4-Axis SVG Neurophysiological Radar Chart** plotting `额中线 θ`, `体感 μ 调制`, `频谱平衡`, `功能连接` with filled translucent clinical teal polygon + vertex dots + crisp numeric readouts.
  3. **Prioritized EMG / 不适度 Guard Bar** with `0.70` hard-override threshold tick and immediate warning highlight when triggered.

### 2.6 Upgraded `EegWaveformCanvas.vue` (Clinical EEG Monitor)
- High-DPI `<canvas>` with subtle clinical time-gridlines, per-channel baseline & `±scale` labels, **interactive scale selector** (`±50 µV` / `±100 µV` / `±200 µV`), **Pause/Freeze Trace** toggle for inspection, and live **per-channel RMS & band activity readout**.

---

## 3. Upgraded Views & Layout Polish (`clinical-console/src/views/`)

- **`App.vue`**:
  - Integrate `StartupSplash.vue`.
  - Refined custom SVG brand emblem in the sidebar header (`智针脑康` · `中西医双模式工作台`).
  - Keep the clean left rail with navigation tabs, full patient archive (create/edit/archive + FMA-UE / MAS / 中医证型 badges), and live connection footer.
- **`SessionControlView.vue`**:
  - Clean, balanced clinical grid with zero crowding:
    - Top header: Mode segmented control (`模式 A · 脑控肌肉电刺激 MI-FES` / `模式 B · 穴位电刺激得气闭环 TEAS-Deqi`) + patient clinical summary pill (`患侧` / `FMA-UE` / `证型`).
    - Row 1 (Primary Clinical Cockpit):
      - Left: Parameter Deck + Start/Pause/Stop controls + **Patient Guidance Phase Strip** (clear current phase instruction for the patient + progress bar + stepper).
      - Right: Mode A `运动意图解码仪表` OR Mode B upgraded `DeqiGaugePanel` (Radial Gauge + 4-Axis Radar).
    - Row 2 (Visual Neuro-Biofeedback Studio — 3-column responsive grid):
      - `CorticalTopoMap` (8-ch 10-20 scalp activity & connectivity)
      - `AcupointAnatomyPanel` (interactive target limb / acupoint meridian selector & stimulation animation)
      - `StimWaveformScope` (live biphasic charge-balanced oscilloscope & µC safety bar)
    - Row 3 (Analytics & Audit):
      - Upgraded `TrendChart` (crisp SVG dual-axis curve with gridlines, hover crosshair/latest badge, threshold dashed line)
      - Structured `训练事件` audit feed with color-coded event badges.
- **`SignalCalibrationView.vue`**:
  - Upgraded `EegWaveformCanvas` + `CorticalTopoMap` side-by-side summary + 8-channel impedance/quality cards + artifact blanking counter.
- **`ClinicalHistoryView.vue`** & **`ConsoleSettingsView.vue`**:
  - Polish typography, KPI summary cards, mode pills, and safety ceiling comparison table for complete visual cohesion across all 4 tabs.

---

## 4. Acceptance Gates

1. `PYTHONPATH=src /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 -m unittest discover -s tests -v` — all **43/43** tests pass.
2. `/opt/homebrew/bin/npm --prefix clinical-console run build` — **zero** TypeScript (`vue-tsc --noEmit`) or Vite build errors.
3. Responsive layout & clean CSS with zero overlapping elements or horizontal scrollbars at 1280×800 and 1440×900.
4. No `npm install`, no git commits, no stray temp files.
