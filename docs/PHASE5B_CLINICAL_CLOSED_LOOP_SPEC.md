# Phase 5B Update Spec: Active/Passive Stroke Rehabilitation Macro-Loop, Independent Efficacy Evaluation & Platform-to-Mode Team Structure

**Objective**: Revise `docs/TECHNICAL_ROADMAP_AND_COLLABORATION.md`, `scripts/generate_architecture_figures.py`, and the 3 figures in `docs/figures/` to reflect the refined clinical concept and team collaboration structure:
1. **Active vs. Passive Stroke Rehabilitation Positioning**:
   - **主动治疗（脑控肌肉电刺激 `MI-FES`）**: Active paradigm — decodes the stroke patient's motor intent for specific target gestures (e.g., hand opening 手掌张开, grasping 抓握, wrist extension) that the patient cannot perform independently, and triggers FES on target muscles to execute the intended gesture, closing the central-peripheral Hebbian loop.
   - **被动治疗（穴位电刺激 `TEAS-Deqi`）**: Passive monitoring & neuromodulation paradigm — does NOT require the patient to imagine which acupoint to stimulate; instead uses online EEG to objectively quantify the hard-to-measure therapeutic/Deqi neural effect of acupuncture/acupoint stimulation, and dynamically optimizes stimulation waveforms/parameters or recommends acupoint adjustments to find a better regimen.
2. **Two-Tier Closed Loop & Independent Efficacy Attribution (Macro-Loop + Micro-Loop)**:
   - **Micro-Loop (Single Session)**: Each session locks to ONE mode (`active_only` or `passive_only`) and logs mode-specific real-time neurophysiological responses.
   - **Macro-Loop (Multi-Session Course)**: `主动治疗 / 被动治疗 → 标准化评估检查点 → 进入下一疗程处方决策`.
   - **Solving Confounding / Independent Efficacy Evaluation**:
     - Standardized Assessment Gate combines **common clinical/EEG baselines** (resting-state EEG symmetry/network + FMA-UE / MAS) with **mode-specific immediate response profiles**.
     - Software enforces session arm tagging (`active_only`, `passive_only`, `sequential_passive_then_active`) and inserts mandatory **Pre / Mid / Post resting-state EEG checkpoints (2–3 min)** before any mode transition.
     - Experimental validation roadmap explicitly includes **single-mode control / within-subject crossover (with washout period)** so active-only effect, passive-only effect, and sequential synergy can be independently attributed.
3. **Team Collaboration Structure ("Platform/Frontend Trunk -> Dual-Mode Extensions")**:
   - **主干（前端与公共平台路线 — Lead）**: Clinical workstation UI/UX, patient & course orchestration, standardized assessment & independent attribution reports, MetaBCI common pipeline (`brainflow`/`brainstim`/bridge) and unified hardware/algorithm interface contracts.
   - **延伸分支 A（主动手势应用组 — MI-FES）**: Specific gesture motor-intent decoding (hand opening/grasp) + muscle-channel FES mapping & trigger tuning.
   - **延伸分支 B（被动穴位应用组 — TEAS-Deqi）**: Acupoint stimulation protocols, EEG therapeutic/Deqi quantification calibration (with MASS/VAS scales), and parameter/waveform/acupoint optimization policies.
   - **底层协同（硬件与采集组）**: Ultra-micro EEG real-device SDK/trigger sync + custom dual-mode stimulator firmware & independent hardware cutoff.

---

## Required Updates

1. **`docs/TECHNICAL_ROADMAP_AND_COLLABORATION.md`**:
   - Rewrite/refine Chapters 1–5 so the entire document centers cleanly on:
     - Active (gesture MI-FES) vs Passive (acupoint EEG assessment & optimization) clinical logic for stroke rehabilitation;
     - The two-tier closed loop (`治疗 → 独立评估 → 下一疗程`) and a dedicated, crisp subsection explaining how software checkpoints + experimental crossover design solve **independent efficacy attribution** without confounding;
     - The "Frontend & Common Platform Trunk -> Dual-Mode Application Extensions + Hardware Support" team collaboration model, with clear handoff contracts, directory ownership, and M0–M3 DoD gates.
2. **`scripts/generate_architecture_figures.py`** + **`docs/figures/fig1..fig3.{png,pdf}`**:
   - **`fig1_system_architecture.{png,pdf}`**: Show the **Two-Tier Clinical Closed-Loop Architecture** — Top/Center: 临床前端与疗程评估中枢（前端主干） → branches into **主动治疗分支（MI-FES 设定手势代偿）** and **被动治疗分支（TEAS-Deqi 脑电疗效评估与方案寻优）** → converges into **标准化评估检查点（通用基线 + 模式独立归因）** → loops back to **下一疗程处方决策**, backed by MetaBCI `brainflow`/`brainda`, shared safety interlock, and ultra-micro EEG / custom dual-mode stimulator hardware layer.
   - **`fig2_dual_mode_closed_loop.{png,pdf}`**: Left column = **主动治疗（MI-FES 设定手势代偿微闭环）**; Right column = **被动治疗（TEAS-Deqi 脑电疗效评估与寻优微闭环，标注“无需想象穴位”）**; Bottom bar = **独立疗效评估检查点与防混杂机制（Pre/Mid/Post 静息态 + `protocol_arm` 隔离 + 交叉洗脱 → 下一疗程决策）** + 共用安全互锁。
   - **`fig3_roadmap_and_team_collab.{png,pdf}`**: Show the **Platform/Frontend Trunk -> Dual-Mode Application Extensions** collaboration & M0–M3 roadmap (4 lanes: ① 前端与公共平台主干, ② 主动手势应用延伸 [MI-FES], ③ 被动穴位应用延伸 [TEAS-Deqi], ④ 底层硬件与真机协同 [超微脑电 + 自研电刺激器]), highlighting how the trunk defines unified frontend/assessment contracts and branches into both modes, culminating in M2–M3 independent efficacy evaluation!

---

## Acceptance Gates (Strict)

- Run `MPLCONFIGDIR=/tmp/mpl_cache /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 scripts/generate_architecture_figures.py`.
- Verify **0 overlapping words and 0 clipped boxes** across all 3 PDFs via `/opt/homebrew/bin/pdftotext -bbox` and minimum word/connector clearance > 4 pt, with PingFang SC & Helvetica Neue embedded.
- Do NOT modify `src/`, `clinical-console/`, or `tests/`; do NOT create git commits.
