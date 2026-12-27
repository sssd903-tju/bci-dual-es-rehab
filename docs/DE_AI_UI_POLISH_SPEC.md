# Specification: De-AI Clinical Console Redesign (Authentic Medical Workstation Parity)

**Problem**: While `SignalMonitorView`, `CalibrationView`, `ClinicalHistoryView`, and `ConsoleSettingsView` follow a restrained clinical style, `SessionControlView.vue` (and `Hand3DStage.vue` / `CorticalTopoMap.vue`) still looks unmistakably "AI-generated SaaS dashboard":
- 6 separate bordered `.panel` bento cards crammed onto one screen simultaneously;
- Decorative Lucide icons prefixed onto `<h2>` headings (`<Hand/>`, `<Radio/>`, `<ScrollText/>`);
- A gimmicky circular CSS donut gauge (`.dial`) for MI confidence;
- A giant numbered wizard stepper (`1 / 2 / 3` circles + full-width progress bar);
- Cluttered floating pills/hints overlaid inside the 3D hand canvas (`右手 · 动作预览`, `拖动旋转 · 滚轮缩放`, `CH3 ...`);
- Excess `.badge` pills and card-in-card nesting.

**Goal**: Redesign `SessionControlView.vue`, `Hand3DStage.vue`, `CorticalTopoMap.vue`, and supporting CSS in `clinical.css` so the entire workstation feels like an **authentic, calm, human-designed medical instrument** (exact design parity with the flat-white, hairline-divided, open-canvas workstation architecture: `#FFFFFF` main canvas, `1px solid var(--line)` structural dividers, pure typography headings with zero decorative icons, tabular readouts, zero card clutter).

---

## 1. Specific Redesign Rules (Strict)

### 1.1 Split `SessionControlView.vue` into Two Calm Clinical Modes (`方案配置` | `实时监护`)
Mirror authentic clinical workflow separation instead of cramming setup + live monitoring into one crowded dashboard:
- **Top Header (`page-heading`)**:
  - Left: `<h1 class="page-title">在线训练</h1>` + subtle flat segmented switcher: `方案配置` | `实时监护` (auto-switches to `实时监护` when a training session starts; user can toggle freely anytime!).
  - Right: quiet inline phase/status text + primary `开始训练` button (when idle) or `查看 EEG1 报告` button (when completed).
- **Mode 1 — `方案配置` (Open Flat-White 2-Column Prescription Layout, ZERO `.panel` card boxes!)**:
  - Clean 2-column grid separated by generous whitespace / hairline border (`minmax(0, 1.15fr) minmax(320px, 0.85fr)`):
  - **Left Column** (stacked sections separated ONLY by `border-top: 1px solid var(--line)` and generous vertical spacing, pure text `<h2>` headings with **ZERO** icons):
    1. **`目标手势`**: Clean 2-column or 3-column radio selection grid (like clinical scenario tiles: crisp `1px solid var(--line)` border, `4px` radius, pure white interior, subtle `var(--primary-soft)` + `var(--primary)` border when selected — showing gesture name e.g. `手掌张开` + quiet muted target muscle e.g. `CH1 指总伸肌`). No cramped 5-button segmented strip!
    2. **`训练处方`**: Clean flat form rows for `训练方案` (`A 组 · 主动训练` / `C 组 · 主动首段`), `基线时长 (s)`, `试次数`, `提取时长 (s)`.
    3. **`FES 刺激参数`**: Clean tabular sliders + numeric inputs (`电流 mA` / `脉宽 μs` / `频率 Hz`) + compact inline `StimWaveformScope` (flat hairline border, no outer card wrapper).
    4. **`单试次时序`**: Flat `TrialTimingBar` directly below a hairline divider (no `.panel` box).
  - **Right Column** (calm sticky preview & launch column separated by `border-left: 1px solid var(--line)`):
    - Quiet header row: `手势预览` + subtle text actions (`还原静息` / `重置视角`).
    - Clean `Hand3DStage` sitting directly on a pale `#F8FAFC` framed canvas with **ZERO** floating pills or `"拖动旋转 · 滚轮缩放"` hint spam inside the viewport.
    - Clean caption metadata below the 3D stage (2-row tabular definition list): `当前患者` (`姓名 · 患侧`), `目标通道` (`CHx · 肌肉群`), `预计时长`.
- **Mode 2 — `实时监护` (Focused Live Clinical Monitor, ZERO donut gauges, ZERO numbered wizard circles!)**:
  - **Quiet Clinical Phase Strip** at top: flat horizontal 3-segment indicator (`EEG0 静息基线` · `MI-FES 运动想象与反馈` · `EEG1 提取检查窗`) using understated typography + subtle dot/underline + thin `2px` hairline progress rule. NO giant numbered circle bubbles!
  - **Clean 2-Column Open Monitor Layout** separated by `1px solid var(--line)`:
    - Left column: Live `Hand3DStage` (smoothly animated by live MI confidence & FES trigger) + hairline divider + live `StimWaveformScope`.
    - Right column:
      1. **Tabular Clinical Readout Strip** (flat 3-column horizontal KPI row with `1px` dividers — **completely remove `.dial` circular gauge!**):
         - `意图置信度` (crisp `28px` tabular number + thin `4px` horizontal threshold bar with tick at `τ_mi`)
         - `对侧 ERD` (`dB` tabular readout)
         - `驻留 / 触发` (`当前驻留窗` · `已触发 / 总试次`)
      2. **Real-Time `TrendChart`**: Flat SVG confidence curve with hairline gridlines (no outer card box).
      3. **Compact `事件日志`**: Flat scrollable list with monospaced sample-clock timestamps (`00:08.8`) and event text (no heading icon, no outer card box).

### 1.2 Clean Up `Hand3DStage.vue`, `CorticalTopoMap.vue`, and `clinical.css`
- **`Hand3DStage.vue`**:
  - Remove floating corner pills (`右手 · 动作预览`, `CHx ...`, `拖动旋转 · 滚轮缩放`) from inside the Three.js canvas so the sculpted 3D hand breathes cleanly like a clinical anatomy viewer. Expose/keep `还原静息` & `重置视角` as clean quiet controls outside/above the viewport.
  - Slightly soften the 3D background to crisp clinical `#F8FAFC` with a subtle `1px solid var(--line)` border (`border-radius: 6px`).
- **`CorticalTopoMap.vue`**:
  - Remove `<section class="panel scalp">` card box and `.badge teal` pill; render flat inside `SignalMonitorView`'s right `scalp-panel` with plain `<h2>感觉运动区</h2>` + quiet muted text `对侧 C3/C4`.
- **Zero Decorative Icons on Section Headings**:
  - Audit ALL `views/*.vue` and `components/*.vue`: remove `<Hand>`, `<Radio>`, `<ScrollText>`, or any other Lucide icon placed inside `<h2>` section headings. Keep icons ONLY on sidebar navigation items and primary action buttons (`Play`, `Pause`, `Square`, `OctagonPause`, `FileText`).
- **Delete Dead CSS**:
  - Remove `.dial`, `.steps` wizard circle styling, and unused `.panel` dashboard grid rules from `clinical.css` so the stylesheet stays tight and clean.

---

## 2. Hard Constraints & Acceptance Gates

- **Do NOT touch `eeg-bridge/`** (all 49 Python tests must remain 100% green).
- **Do NOT touch `docs/TECHNICAL_ROADMAP_AND_COLLABORATION.md`, `docs/HARDWARE_INTERFACE_CONTRACT.md`, `docs/figures/`, or `scripts/generate_architecture_figures.py`**.
- **Do NOT run `npm install` or create git commits**.
- Preserve ALL existing functionality (patient archive, 5 gestures + 3D hand animation, FES parameters & safety caps, `EEG0 → MI-FES → EEG1`, `Eeg1ReportDialog`, calibration, history, settings, Tauri IPC, Spacebar pause/resume, E-Stop).
- Verify all gates pass:
  1. `PYTHONPATH=eeg-bridge /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 -m unittest discover -s eeg-bridge/tests` (49/49 pass)
  2. `/opt/homebrew/bin/npm --prefix clinical-console run build` (0 errors)
  3. `/opt/homebrew/bin/node --test clinical-console/tests/*.test.mjs` (all pass; update tests if any selector changed)
  4. `PATH="/opt/homebrew/bin:$PATH" CARGO_NET_OFFLINE=true /opt/homebrew/bin/npm --prefix clinical-console run tauri -- build --bundles app` (rebuild the native `.app` cleanly so double-clicking `启动临床控制台.command` immediately launches the redesigned UI!)
