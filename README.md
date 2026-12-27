# 脑机双模电刺激 · 中西医融合卒中康复工作台

本仓库实现 [MI-FES 系统规格](docs/MI_FES_EEG1_SYSTEM_SPEC.md) 中的主动训练模块。训练从 EEG0 静息基线开始，经过运动想象与模拟电刺激反馈，最后提取 EEG1。Tauri v2 桌面端管理本机 Python 信号桥，Vue 界面通过 REST 提交操作，通过 SSE 接收状态。采样时钟、解码、互锁和记录均由信号桥维护。

**仅用于软件仿真与台架协议开发。** 启动器固定使用合成脑电、虚构档案和模拟刺激应答。界面中的电流、肌群映射、校准分数和策略提示只用于复现软件行为。没有人体试验、硬件安全或临床有效性验证。禁止用于人体刺激、真实患者档案或临床决策。服务无鉴权，本地记录为明文，只监听回环地址。

## 界面预览

### 五种卒中康复 3D 目标手势（支持左右患侧切换）

![五种卒中康复 3D 手势总览](docs/screenshots/ui_gestures_gallery.png)

### 在线训练 · 方案配置（手势预览、处方与 FES 双相波形设定）

![在线训练方案配置界面](docs/screenshots/ui_setup_console.png)

### 在线训练 · 实时监护（EEG0 → MI-FES → EEG1 闭环遥测与事件日志）

![在线训练实时监护界面](docs/screenshots/ui_live_monitor.png)

### 信号监测 · 8 导联脑电波形、感觉运动区地形图与阻抗状态

![信号监测界面](docs/screenshots/ui_signal_monitor.png)

> 系统总体双层闭环架构图与团队协作路线见 [系统总体架构图](docs/figures/fig1_system_architecture.png)、[单模式微闭环与三轨时间轴](docs/figures/fig2_dual_mode_closed_loop.png) 及 [技术路线与协作指南](docs/TECHNICAL_ROADMAP_AND_COLLABORATION.md)。

## 在 macOS 上运行

1. 双击 [启动临床控制台.command](启动临床控制台.command)。启动器优先打开本仓库内的 `脑机双模电刺激.app`。没有构建产物时，启动器运行 `npm run tauri dev`，首次编译可能需要几分钟。桌面窗口自动连接信号桥，无需另开浏览器或启动后端。
2. 在左栏展开「患者档案」选择虚构档案。林晓川展示右手，周明月展示左手。用铅笔按钮修改患侧、评分、证型、备注和默认手势，用加号新建档案。展开「查看已归档」可恢复档案。
3. 在「训练控制台」选择手势，拖动模型旋转，滚轮缩放，或切换静息预览。
4. 选择 A 组或 C 组首段。默认 EEG0 与 EEG1 各 4 秒，中间 3 次试次，全程 24.8 秒。点击「开始训练」。两端静息窗可独立配置为 1–180 秒。
5. 在「信号监测」查看 8 导联原始波形、阻抗、消隐计数与对侧 μ 变化。「冻结」只冻结波形。训练结束后在「训练记录」打开 EEG1 报告，展开 JSON。
6. 按空格键暂停或继续。编辑表单、操作按钮或打开对话框时保留原有键盘行为。暂停会停止模拟输出。继续时重新授权，受中断的刺激串不会重发。急停锁存后须输入非空操作员编号，确认停止应答才能解锁。解锁不会重启训练。
7. 桌面端退出时向托管信号桥发送 SIGTERM。信号桥停止模拟输出，将未完成的会话保存为已中止，不生成 EEG1 报告。桌面端最多等待 2.5 秒，超时会强制终止进程。请先正常结束训练，确保记录完整。

### 本机环境与调试

如果项目放在「下载」文件夹，macOS 首次打开应用时可能询问是否允许访问该文件夹。工作台需要读取项目中的信号桥和写入仿真记录。允许访问后，工作台会自动继续连接。

运行需要项目目录、Python 3.11、NumPy 和 SciPy。桌面端优先使用 `/Library/Frameworks/Python.framework/Versions/3.11/bin/python3`，找不到时使用 PATH 上的 `python3`。开发与打包还需要本机 Rust 工具链、已缓存的 Cargo 依赖和已有的 `clinical-console/node_modules`。串口台架适配器按需导入 pyserial。

桌面信号桥使用系统分配的回环端口。可在「系统设置」查看地址和进程号，打开记录目录，或在待机时重启信号桥。需要更新本机应用时，在仓库根目录执行以下命令。

```sh
CARGO_NET_OFFLINE=true /opt/homebrew/bin/npm --prefix clinical-console run tauri build -- --bundles app -- --offline
```

侧栏和启动页只显示名称与副标题。macOS 发行包使用系统默认图标。当前 Tauri 版本在编译时要求读取 RGBA PNG，`build.rs` 在 Cargo 的 `OUT_DIR` 生成一个透明像素供编译宏读取，创建窗口前清除该设置。无需维护图标文件。

如需单独调试后端，双击 [启动信号解码桥.command](启动信号解码桥.command)。已有前端构建时可直接访问 <http://127.0.0.1:8780>。开发时也可以另开终端运行 `/opt/homebrew/bin/npm --prefix clinical-console run dev` 并访问 <http://127.0.0.1:5173>。关闭浏览器不会终止独立信号桥，结束调试时在其终端按 Control-C。

## 采集与判决

- [默认配置](eeg-bridge/configs/mi_fes_default.json) 固定 250 Hz，导联依次为 Fz、FCz、C3、Cz、C4、CP3、CP4、Pz。电压数组为采样点 × 导联，单位 μV。Marker 使用从零开始的样本索引。BaseAmplifier、RingBuffer、Marker 和分窗解码按 MetaBCI 的职责划分。
- [信号处理](eeg-bridge/eeg_bridge/dsp.py) 每 25 点更新一次，先对刺激脉冲起点及下一点做前值保持，再用持久化 SOS 状态进行 50 Hz 陷波和 θ、μ、β、30–45 Hz 滤波。消隐、断导、持续平线、非有限值、幅度或高频异常均阻断相应窗口的判决。高频功率仅作为 EMG 代理量。
- 每试次按静息 1.0 秒、提示 0.8 秒、想象 2.0 秒、反馈 1.0 秒、间隔 0.8 秒推进。默认模型比较最近已完成的 1 秒与试次静息窗。右手使用 C3，左手使用 C4。μ 与 β 功率比转为 dB 后取平均，负值表示去同步化。默认连续 3 窗置信度 ≥ 0.70 且进入反馈时仍满足条件才触发。每试次最多一串，串结束后至少 2 秒不得再次触发。
- 「个体校准」用 12 个合成静息和 12 个合成想象 epoch 训练正则化 CSP + LDA。四折验证逐折重拟合空间滤波器和分类器。模型按患者、患侧、手势隔离。训练或载入立即启用，保存后可跨重启载入，切回 ERD 保留磁盘文件。这里判断预选手势的想象与静息，手势类别由操作者指定。
- [硬件协议](docs/HARDWARE_INTERFACE_CONTRACT.md) 规定 CRC16-CCITT-FALSE、UM 小端脑电和大端刺激帧。主机按单相电荷 = mA × μs / 1000 检查 10 μC、25 mA、400 μs、50 Hz、5 秒及斜坡限制。起始和换通道的电流上调上限为 5 mA。缺失心跳禁止提交，超时发送 STOP，异常应答锁存并尝试 ESTOP。模拟器按样本时间检查，串口适配器另有实时监测线程。主机逻辑无法替代固件看门狗和物理急停。

| 手势 | ID | 通道 | 模拟目标 |
| --- | --- | --- | --- |
| 手掌张开 | hand_open | CH1 | 指总伸肌 |
| 全掌抓握 | full_grasp | CH2 | 指浅、深屈肌 |
| 拇食指对捏 | pinch_grip | CH3 | 大鱼际、拇食指屈肌 |
| 腕背伸 | wrist_extension | CH4 | 桡、尺侧腕伸肌 |
| 三指抓握 | tripod_grasp | CH5 | 拇、食、中指协同肌群 |

## 数据与模块交接

桌面端使用 `eeg-bridge/recordings/`。独立信号桥沿用仓库根目录下的 `recordings/`，也可用 `--recordings` 指定目录。两个默认目录各自保存数据。目录中的 `patients.json` 保存档案，`<patient_id>/models/` 保存模型。每次会话独立写入 `<patient_id>/<session_id>/`。

| 文件 | 内容 |
| --- | --- |
| eeg.npz | 原始 uv、脉冲掩码 pulses、导联 channels、采样率 fs |
| session.json | 参数、解码器、带采样索引的事件、逐试次命中与置信度、确认与触发延迟、刺激串及中断标记 |
| eeg1_handoff.json | 仅完成会话写入。含 EEG0、EEG1、任务汇总、差值与下游仿真提示 |

BSI 对 C3/C4 与 CP3/CP4 的 θ、μ、β 功率绝对差除以双侧功率和后取均值。质量为有效样本比例。疲劳斜率取试次平均 ERD 对试次序号的线性斜率，单位 dB/次。EMG 紧张比比较想象末窗与 EEG0，高频变化率为 EEG1 / EEG0 − 1。刺激计数来自模拟应答，无法证明发生了肌肉运动。

本模块按系统规格使用 `arm_a_active` 和 `arm_c_block1_active`。C 组仅导出主动首段，Mode B 需独立复核和启动。演示短窗不可替代[技术路线](docs/TECHNICAL_ROADMAP_AND_COLLABORATION.md)的独立评估。下游实现 [RehabModePlugin](eeg-bridge/eeg_bridge/modes/base.py) 即可接入。示例在已设置 `PYTHONPATH=eeg-bridge` 的 Python 中运行，传入 C 组报告路径。

```python
from pathlib import Path
from eeg_bridge.modes.teas_deqi_contract import load_handoff, TeasDeqiContract

def review(report_path: str):
    checkpoint = load_handoff(Path(report_path))
    return TeasDeqiContract().prepare(checkpoint)
```

## 本机接口

POST 请求使用 JSON 对象。无参数时传 `{}`。前后端字段见 [Python 类型](eeg-bridge/eeg_bridge/types.py) 和 [TypeScript 类型](clinical-console/src/types/protocol.ts)。

同一信号桥进程内，REST 和 SSE 返回的状态快照共用递增的 `snapshot_seq`。控制台忽略晚到的旧快照，重新连接时从新的初始快照开始。即使暂停期间采样序号不变，也能区分暂停、继续和急停应答。

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | /api/bootstrap、/api/state、/api/stream | 初始配置与档案、单次快照、约 10 Hz SSE |
| POST | /api/patients | 新建或按 patient_id 更新及归档 |
| POST | /api/session/start | 必填 patient_id、gesture_id。可传 protocol_arm、trials、pre_seconds、post_seconds、fes |
| POST | /api/session/pause、/api/session/resume、/api/session/stop | 暂停、继续、终止 |
| POST | /api/estop、/api/clear-estop | 锁存、用 operator_id 确认解除 |
| POST | /api/calibration/{status,run,save,load,reset} | 传 patient_id、gesture_id 操作模型 |
| GET | /api/history、/api/report | 查询参数 patient_id，报告另需 session_id |

## 验证

```sh
PYTHONPATH=eeg-bridge /Library/Frameworks/Python.framework/Versions/3.11/bin/python3 -m unittest discover -s eeg-bridge/tests -v
ruff check eeg-bridge
/opt/homebrew/bin/npm --prefix clinical-console run build
/opt/homebrew/bin/node --test clinical-console/tests/*.test.mjs
PATH="/opt/homebrew/bin:$PATH" cargo check --offline --manifest-path clinical-console/src-tauri/Cargo.toml
PATH="/opt/homebrew/bin:$PATH" cargo test --offline --manifest-path clinical-console/src-tauri/Cargo.toml
PATH="/opt/homebrew/bin:$PATH" cargo clippy --offline --manifest-path clinical-console/src-tauri/Cargo.toml --all-targets -- -D warnings
```

Python 测试使用临时目录、内存串口和内存 HTTP/SSE 请求。前端测试使用可直接加载 TypeScript 的 Node.js，模拟浏览器与桌面连接，读取两侧真实 GLB 文件检查关节姿势。Rust 测试检查窗口权限，并用短时子进程检查启动、重启、超时与退出。生产构建复制左右手 GLB 及[手部模型 MIT 许可](clinical-console/public/models/LICENSE-MIT-hand-models.txt)。WebGL 2 不可用时保留文字动作提示。
