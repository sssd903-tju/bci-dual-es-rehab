# 团队协作与开发指南（Contributing）

本项目为 **《中西医融合的脑机驱动双模式电刺激卒中康复系统》** 软件主干仓库，采用 **“前端与公共平台主干 × 双模式纵深应用 × 硬件真机协同”** 的并行协作模式。

---

## 1. 环境准备与 3 步快速启动

### 前置依赖
- **Python 3.11+**（需安装 `numpy`、`scipy`，串口联调时额外安装 `pyserial`）
- **Node.js 20+ & npm**（前端 Vue 3 + TypeScript + Three.js）
- **Rust / Cargo**（仅需构建或调试 Tauri v2 原生桌面窗口时安装；仅做后端/算法开发无需 Rust）

### 启动方式
```bash
# 1. 克隆仓库
git clone https://github.com/sssd903-tju/bci-dual-es-rehab.git
cd bci-dual-es-rehab

# 2. 安装前端依赖（仅首次或 package.json 变更时）
npm --prefix clinical-console install

# 3. 跑通后端回归测试（确认环境正常）
PYTHONPATH=eeg-bridge python3 -m unittest discover -s eeg-bridge/tests
```

- **macOS 原生桌面窗口一键启动**：双击根目录 `启动临床控制台.command`（自动托管拉起 `eeg-bridge`，无需打开浏览器）。
- **独立调试后端桥 / 浏览器访问**：双击 `启动信号解码桥.command`（或运行 `PYTHONPATH=eeg-bridge python3 -m eeg_bridge.server`），浏览器访问 `http://127.0.0.1:8780`。

---

## 2. 目录职责边界与协作切入点

为避免多人并行开发产生文件冲突，请按以下主责边界提交改动：

| 负责方向 | 主责目录 / 核心文件 | 说明与切入方式 |
| --- | --- | --- |
| **前端与公共平台主干** | `clinical-console/`、`eeg-bridge/eeg_bridge/server.py`、`session_engine.py`、`stimulator.py` | 临床工作台 UI、3D 骨骼手、疗程状态机、REST/SSE 协议与公共医疗安全互锁 |
| **主动手势组（Mode A · MI-FES）** | `eeg-bridge/eeg_bridge/gestures.py`、`decoder.py`、`dsp.py`、`eeg_checkpoint.py` | 目标手势映射、CSP/LDA/ERD 因果解码、离线回放评测与 `EEG0/EEG1` 特征提取 |
| **被动穴位组（Mode B · TEAS-Deqi）** | `eeg-bridge/eeg_bridge/modes/`（从 `base.py` 与 `teas_deqi_contract.py` 切入） | 消费 `eeg1_handoff.json`，实现“得气”量化与候选调参策略；**只返回候选指令，不绕过公共安全互锁** |
| **硬件与采集组（超微脑电 + 电刺激器）** | `eeg-bridge/eeg_bridge/brainflow.py`、`docs/HARDWARE_INTERFACE_CONTRACT.md` | 超微脑电真机 SDK / 硬件打标接入，以及自研双模式电刺激器串口 CRC16 固件对齐 |

> 完整技术路线、三轨独立疗效归因设计（Arm A / Arm B / Arm C 分块交替）与阶段验收标准见 [`docs/TECHNICAL_ROADMAP_AND_COLLABORATION.md`](docs/TECHNICAL_ROADMAP_AND_COLLABORATION.md) 及 [`docs/figures/`](docs/figures/)。

---

## 3. Git 分支与提交规范

1. **`main` 分支保持随时可演示**：不要直接往 `main` 强推未验证代码。
2. **个人功能分支开发**：
   ```bash
   git checkout main && git pull
   git checkout -b feat/mode-b-teas      # 或 feat/ultramicro-eeg、fix/dsp-warmup 等
   ```
3. **提 Pull Request 前自检清单**：
   - Python 测试全部通过：`PYTHONPATH=eeg-bridge python3 -m unittest discover -s eeg-bridge/tests`
   - 若改动前端，构建与前端测试全部通过：`npm --prefix clinical-console run build && node --test clinical-console/tests/*.test.mjs`
   - 若改动 Tauri Rust 壳，离线检查通过：`cargo test --offline --manifest-path clinical-console/src-tauri/Cargo.toml`

---

## 4. 两条不可突破的红线

1. **严禁提交真实患者/受试者脑电与隐私数据**：`recordings/` 已在 `.gitignore` 屏蔽，真实实验数据只存本地或课题组加密盘；仓库内只放纯合成或完全脱敏的短测试样例。
2. **严禁提交构建产物与绕过安全互锁**：`node_modules/`、`clinical-console/dist/`、`src-tauri/target/` 不进 Git（安装包统一通过 GitHub Releases 分发）；所有电刺激输出指令必须经 `SafetyInterlock` 校验，任何模式插件不得直接操作串口硬件。
