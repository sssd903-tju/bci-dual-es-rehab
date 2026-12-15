# Phase 5C Specification: De-AI / Journal-Grade Scientific Redesign of Fig 1 & Fig 2

**Objective**: Redesign `fig1_system_architecture.{png,pdf}` and `fig2_dual_mode_closed_loop.{png,pdf}` in `scripts/generate_architecture_figures.py` to eliminate the "AI / SaaS slide deck" look (uniform stacked pastel rounded cards, oversized solid dark banner headers, top-right Notion-style status tags, text-only boxes) and elevate them to **authentic *Nature Biomedical Engineering* / *IEEE TNSRE* / NSFC-proposal scientific block diagrams**.

Leave `fig3_roadmap_and_team_collab` and `docs/TECHNICAL_ROADMAP_AND_COLLABORATION.md` untouched.

---

## 1. Anti-AI Visual Principles (Mandatory)

1. **No giant solid dark/colored pill banners** and **no uniform pastel-filled SaaS cards**.
   - Use crisp **white interiors (`#FFFFFF`)** with fine neutral slate strokes (`#334155` or `#475569`, `lw=1.0`), minimal corner radius (`pad=0.06` / sharp `2–3 pt` academic corners, NOT big pill rounding), and dashed light-slate subsystem enclosures (`#94A3B8`, `ls="--"`, `facecolor="#F8FAFC"` or transparent) with small crisp **Nature-style panel letters (`a`, `b`, `c`)** in bold Helvetica Neue.
   - Reserve accent colors (`#0F4C81` Navy for Active MI-FES / EEG path, `#0F766E` Teal for Passive TEAS-Deqi path, `#B45309` Amber for Assessment / Adaptation, `#B91C1C` Red for Safety Interlock / Discomfort Override) **strictly for thin left accent rules, arrows, decision diamonds, and tiny schematic waveforms** — never flood large boxes with heavy color.
2. **No Notion/dashboard status pill in the top-right corner** (remove `Phase 5B / 目标架构，当前仅仿真` from the header). Place any scope disclaimer as a quiet, single-line academic footnote at the bottom edge (`注：当前 v0.2 为仿真原型验证，真机同步与独立硬件关断待台架测试。`).
3. **Add subtle, crisp vector scientific motifs** (drawn purely in Matplotlib with clean geometry, zero clutter):
   - A tiny clean **3-channel EEG wave snippet** near EEG acquisition;
   - A tiny clean **biphasic symmetric rectangular pulse** (`+`/`-` square pulse) near FES / TEAS stimulation output;
   - True **control-engineering decision diamonds (`◇`)** for threshold/safety branches instead of stacking uniform rectangles.
4. **Spatial variety & true closed-loop topology**:
   - Do NOT stack 5 identical full-width bars! Arrange blocks spatially like a real systems/control engineering schematic with clear signal flow, orthogonal elbows, and generous whitespace.

---

## 2. Specific Redesign Blueprint

### Fig 1: `fig1_system_architecture.{png,pdf}` — 卒中康复双层闭环系统总体架构
Organize as a **2-tier scientific systems diagram** with clean panel labels `a` (宏观疗程闭环) and `b` (微观实时软硬件底座):
- **Panel a — 宏观疗程闭环（天–周级 · 前端与疗程评估中枢）**:
  - Horizontal left-to-right closed-loop flow inside a crisp dashed enclosure:
    1. `[卒中患者与临床档案]` (患侧 · FMA-UE · MAS · 证型)
    2. `→ [疗程处方与前端中枢]` (单次会话锁单模式 · 分臂隔离)
    3. Forks cleanly into two parallel treatment blocks:
       - Upper (Navy left rule `#0F4C81`): `[主动治疗 · MI-FES]` — 设定手势（张手/抓握/伸腕）意图解码 + 肌肉 FES 代偿
       - Lower (Teal left rule `#0F766E`): `[被动治疗 · TEAS-Deqi]` — 无需想象穴位 · 刺激后脑电得气评估与波形/穴位寻优
    4. Converges into `[标准化评估检查点]` (Pre/Mid/Post 静息态 EEG + 临床量表 + 按 `protocol_arm` 独立归因)
    5. `→ [下一疗程处方决策]` with a clean orthogonal **upper return feedback line** looping all the way back to `[疗程处方与前端中枢]` (`延续 / 进阶主动 / 调整穴位或参数`).
- **Panel b — 微观实时软硬件支撑层（毫秒–秒级 · 双向接入面板 a）**:
  - Clean 4-block horizontal signal-to-actuation chain across the bottom, with crisp vertical bus arrows connecting upward into Panel a's treatment blocks:
    1. `[超微脑电采集]` (含迷你多道 EEG 波形示意 · 8 导联 250 Hz)
    2. `→ [MetaBCI 兼容流与因果处理]` (`brainflow` 同步缓冲 + `brainda` 严格因果滤波/去伪迹)
    3. `→ [共用医疗安全互锁]` (Red left rule `#B91C1C` · 模式限幅 · 单相电荷 · 看门狗 · 锁存急停)
    4. `→ [自研双模式电刺激器]` (含迷你双相对称脉冲示意 · 串口 CRC16 · 硬件独立关断)
  - Plus a clean compact `[审计与回放存储]` (`session_meta / events / eeg_snapshot`) tapped off the bus.

### Fig 2: `fig2_dual_mode_closed_loop.{png,pdf}` — 主/被动单模式微闭环与独立疗效评估设计
Organize into **3 crisp scientific panels (`a`, `b`, `c`)**:
- **Panel a (Top-Left) — 主动治疗微闭环（MI-FES 设定手势代偿）**:
  - True control-system feedback loop (NOT a plain vertical list!):
    - Top: `[卒中患者：想象设定手势]` (张手 / 抓握 / 伸腕)
    - Right/Down: `→ [因果滤波与对侧 μ/β ERD · CSP/LDA]`
    - **Decision Diamond (`◇`)**: `连续 3 窗 ≥ 0.70 且过不应期?`
      - `否` branch loops cleanly back to waiting/reset (`清零继续监测`)
      - `是` branch `→ [安全互锁 → 双相 FES 输出]` (with mini biphasic pulse motif!)
    - Outer sensory-motor feedback arrow from FES output back to `[卒中患者]` labeled `动作代偿与本体感觉回传`.
- **Panel b (Top-Right) — 被动治疗微闭环（TEAS-Deqi 脑电评估与寻优）**:
  - True adaptive closed-loop schematic:
    - `[穴位电刺激输出]` (with mini dense-disperse pulse motif) `→ [患者被动响应（无需想象穴位）]` `→ [刺激后无伪迹窗 · 四维得气 D(t)]` (额中线 θ 35% · 体感 μ 30% · 频谱平衡 15% · 连接性 20%)
    - **Priority Safety Diamond (`◇`, Red border)**: `EMG/不适度 ≥ 0.70?`
      - `是` → `[立即降流 25% 并保护保持]`
      - `否` → **3-way adaptive selector**: `D < 0.35 升流` | `D ≥ 0.65 守气维持` | `适应回落 切 2/100 Hz 疏密波`
    - Feedback line returns cleanly to `[下一脉冲串参数与调穴建议]` → `[穴位电刺激输出]`.
- **Panel c (Bottom Full-Width) — 独立疗效归因与防混杂实验时间轴（Timeline Schematic）**:
  - Instead of a text paragraph in a beige box, draw a **crisp horizontal clinical trial timeline** showing 3 parallel arms (`Arm A 纯主动` / `Arm B 纯被动` / `Arm C 序贯：被动 → 主动`) aligned vertically at **Pre 静息基线 (2–3 min)** → **治疗段** (with **Mid 静息检查点** strictly separating Passive and Active in Arm C!) → **Post 静息 + FMA-UE/MAS** → **洗脱期（Washout）与交叉对照** → **独立归因输出（主动效应 / 被动效应 / 序贯增益）**!

---

## 3. Acceptance Gates

1. Run `MPLCONFIGDIR=/tmp/mpl_cache /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 scripts/generate_architecture_figures.py`.
2. Verify **0 overlapping words**, **0 clipped boxes**, and **minimum word/connector gap ≥ 5 pt** across `fig1_system_architecture.pdf` and `fig2_dual_mode_closed_loop.pdf` using `/opt/homebrew/bin/pdftotext -bbox`, with PingFang SC + Helvetica Neue embedded.
3. Do NOT touch `fig3_roadmap_and_team_collab`, `src/`, `clinical-console/`, `tests/`, or create git commits.
