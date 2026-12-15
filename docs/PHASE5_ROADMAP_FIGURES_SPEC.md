# Phase 5 Specification: Technical Roadmap, Architecture Diagrams & Team Collaboration Plan

**Objective**: Produce a clear, honest, publication- and kickoff-ready technical roadmap, 3 high-resolution architecture/roadmap/collaboration figures (PNG + PDF), and an actionable intra-team collaboration guide for **《中西医融合的脑机驱动双模式电刺激卒中康复系统》** (no packaging or build changes needed).

---

## 1. Deliverables

1. **`docs/TECHNICAL_ROADMAP_AND_COLLABORATION.md`** (Chinese, structured for team kickoff, proposal defense, and cross-disciplinary execution):
   - **第 1 章：核心立意与中西医融合闭环机制**
     - 痛点分析：传统被动 FES 缺乏中枢主动参与；传统电针/TEAS 依赖主观“得气”主诉且易发生神经适应，缺少实时客观脑电反馈。
     - 双模式互补定位：
       - **模式 A（脑控肌肉电刺激 `MI-FES`）**：主动运动意图（对侧感觉运动皮层 mu/beta ERD + CSP/LDA）触发双相电荷平衡肌肉电刺激，构建中枢-外周赫布（Hebbian）闭环。
       - **模式 B（穴位电刺激与在线“得气”量化闭环 `TEAS-Deqi`）**：以个体化静息基线为参照，在线提取额中线 $\theta$、体感 $\mu$ 调制、频谱平衡、功能连接四维脑电指标 + EMG/不适度硬防护，将主观“得气”量化为 $D(t)\in[0,1]$，驱动“阈下升流 → 得气守气 → 适应切换疏密波（2/100 Hz）→ 过刺激衰减”的自适应闭环。
   - **第 2 章：当前原型（v0.2）成熟度与“粗糙点”诚实盘点**
     - 清晰对照表：区分【已搭好且通过严格验证的工程骨架】（MetaBCI 分层、严格因果滤波零泄露、双模式状态机、CRC16 协议与安全互锁、临床工作台与 Tauri 打包路径）与【当前尚属仿真占位/待攻坚的真实短板】（超微脑电真实 SDK/传输层未接真机、刺激伪迹需在真实电路上实测抑制、得气指标权重需经健康人/临床 MASS/VAS 量表标定回归、硬件独立看门狗与临床安规需与固件组联合验证）。
   - **第 3 章：四阶段演进技术路线（M0 → M1 → M2 → M3）**
     - **M0（当前已完成）**：MetaBCI 兼容软件骨架 + 合成脑电/模拟刺激闭环 + 协议契约初版 + 桌面打包路径打通。
     - **M1（硬件联调与数据通路打通）**：超微脑电真机接入 `UltraMicroEEG` + 硬件同步打标 + 自研双模式电刺激器串口/CRC16 联调 + 真实刺激伪迹采集与消隐优化。
     - **M2（算法个体化与“得气”标定实验）**：健康受试者 MI-FES 离线/在线校准（CSP/FBCSP）+ 穴位刺激同步采集 EEG 与主观得气量表（MASS/VAS），用真实数据回归/标定 $D(t)$ 权重与适应检测阈值。
     - **M3（预实验验证、桌面工作台精修与临床交付）**：多被试闭环稳定性测试、临床量表与电生理报告导出、最终桌面安装包（macOS/Windows）冻结。
   - **第 4 章：基于 MetaBCI 的软件系统边界与模块归属**
     - 清晰映射 `brainflow` / `brainda` / `brainstim` / `control` / `stimulator` / `bridge` / `clinical-console` 各层职责与代码入口路径。
   - **第 5 章：跨专业组内分工与并行协作机制**
     - 明确 **4 个小组**（① 系统软件与 MetaBCI 集成组、② 电刺激硬件与固件组、③ 超微脑电接入与实验范式组、④ 脑电解码与“得气”量化算法组）的职责边界、输入输出交付物。
     - **契约先行 + Mock 解耦并行开发机制**：以 `docs/HARDWARE_INTERFACE_CONTRACT.md` 为唯一真相源；软件组通过 `SyntheticEEG` + `MockStimulator` 先行开发，固件组用契约中的十六进制测试向量（`123456789 -> 0x29B1`、心跳帧、FES 脉冲帧）独立自测串口协议，避免“硬件等软件、软件等硬件”的串行阻塞。
     - **Git 分支规范、目录所有权（CODEOWNERS 思路）、联调周会与里程碑验收 DoD 清单**。
   - 引用三张插图（`figures/fig1_system_architecture.png`、`figures/fig2_dual_mode_closed_loop.png`、`figures/fig3_roadmap_and_team_collab.png`）。

2. **`scripts/generate_architecture_figures.py`** + **3 Figures in `docs/figures/`** (each exported as BOTH `.png` at 300 DPI AND `.pdf`):
   - `docs/figures/fig1_system_architecture.{png,pdf}`: **系统总体软硬件分层架构图**（5 层清晰结构：硬件传感与执行层 [超微脑电 / 自研双模式电刺激器] → MetaBCI 采集流层 `brainflow` → 严格因果信号处理与双模式解码层 `brainda` → 闭环控制与医疗安全互锁层 `control + stimulator/safety` → 实时桥接与临床工作台层 `bridge + clinical-console + storage`）。
   - `docs/figures/fig2_dual_mode_closed_loop.{png,pdf}`: **双模式闭环控制原理与“得气”量化流程图**（左右双栏清晰对比：左栏 Mode A `MI-FES` 主动意图触发 + 驻留迟滞 + 双相 FES + 不应期；右栏 Mode B `TEAS-Deqi` 静息基线 + 四维脑电特征 + EMG 不适度硬优先门控 → 状态机分支 [阈下升流 / 守气维持 / 适应切疏密波 / 过刺激衰减]）。
   - `docs/figures/fig3_roadmap_and_team_collab.{png,pdf}`: **四阶段技术路线（M0–M3）与四小组并行协作泳道图**（横轴 M0–M3 阶段与里程碑冻结门，纵轴 4 条协作泳道：系统软件组、电刺激硬件/固件组、超微脑电与范式组、算法与得气标定组，清晰标注关键接口交接箭头）。

---

## 2. Visual & Typography Standards (Strict)

- **Python & Env**: `/Library/Frameworks/Python.framework/Versions/3.11/bin/python3` with `MPLCONFIGDIR=/tmp/mpl_cache`.
- **Fonts**: Use PingFang SC (`/System/Library/AssetsV2/com_apple_MobileAsset_Font8/86ba2c91f017a3749571a82f2c6d890ac7ffb2fb.asset/AssetData/PingFang.ttc`) via `matplotlib.font_manager.FontProperties` (or registered font) + `Helvetica Neue` for English/numbers so Chinese text renders sharply with zero tofu boxes.
- **Clinical Color Palette** (matching the workstation):
  - Canvas background: `#FFFFFF`, subtle panel fill: `#F6F7F9` / `#F3F5F8`, hairline borders: `#CBD5E1` / `#E3E8EF`
  - Primary Clinical Navy: `#0F4C81` (soft `#EDF4FA`)
  - TCM / Deqi Clinical Teal: `#0F766E` (soft `#E6F5F2`)
  - Adaptation / Warning Amber: `#B45309` (soft `#FEF6E7`)
  - Safety Interlock / Danger Red: `#B91C1C` (soft `#FEE2E2`)
  - Ink: `#0F2236`, Muted: `#52677D`
- **Zero-Overlap Gate**:
  - Generous padding inside every box, crisp orthogonal arrows (`FancyArrowPatch` / clean elbow connectors) that NEVER cross through text labels.
  - After rendering PDFs, run `/opt/homebrew/bin/pdftotext -bbox` check (via a quick verification script) to confirm **zero overlapping text bounding boxes** and zero clipped margins in all 3 PDFs!

---

## 3. Acceptance Gates

1. `docs/TECHNICAL_ROADMAP_AND_COLLABORATION.md` is complete, candid, actionable, and accurately reflects the repository's actual files and contracts.
2. `MPLCONFIGDIR=/tmp/mpl_cache /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 scripts/generate_architecture_figures.py` executes cleanly and writes all 6 files (`fig1..fig3` `.png` and `.pdf`) under `docs/figures/`.
3. `pdftotext -bbox` overlap check passes with zero overlaps across all 3 PDFs.
4. Do NOT touch `src/`, `clinical-console/`, or `tests/`; do NOT create git commits; leave no stray temp files in workspace.
