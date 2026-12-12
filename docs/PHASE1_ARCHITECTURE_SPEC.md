# Phase 1 System Software Architecture Specification

**Project**: 中西医融合的脑机驱动双模式电刺激卒中康复系统 (Integrated TCM–Western Medicine BCI-Driven Dual-Mode Electrical Stimulation Stroke Rehabilitation System)
**Package Name**: `bci_tcm_rehab`
**Design Basis**: MetaBCI (`brainflow` / `brainda` / `brainstim`) compatible architecture with dedicated medical-safety stimulator HAL and dual-mode closed-loop orchestration.

---

## 1. Runtime & Dependency Constraints

- **Python**: `/Library/Frameworks/Python.framework/Versions/3.11/bin/python3` (Python 3.11.9)
- **Allowed Core Runtime Dependencies** (already installed in host environment):
  - Python 3.11 standard library (`dataclasses`, `enum`, `threading`, `queue`, `json`, `struct`, `logging`, `pathlib`, `time`, `unittest`, `argparse`, `typing`, etc.)
  - `numpy` (2.4.x)
  - `scipy` (1.17.x)
  - `pyserial` (`serial` 3.5) — optional at runtime when using `MockStimulatorTransport`, required only for `SerialStimulatorTransport`
- **MetaBCI Compatibility Rule**:
  - `metabci` is **not** installed in the current environment.
  - The architecture MUST mirror MetaBCI's core abstractions (`BaseAmplifier`, `RingBuffer`, `Marker`, `ProcessWorker` in `brainflow`; preprocessing/decoders in `brainda`; trial paradigm state machines in `brainstim`) AND include an optional `metabci_bridge.py` adapter that detects `metabci` at runtime and bridges our workers/amplifiers when `metabci` is present, while running 100% natively without `metabci`.
- **Sandbox Rules**:
  - Do NOT bind TCP/UDP loopback ports in unit tests (Codex sandbox blocks loopback sockets); test transport framing and stream parsing via in-memory buffers/mocks.
  - Keep all generated files strictly inside this workspace.

---

## 2. Target Directory Structure

Create the following clean, modular repository layout:

```text
.
├── README.md                                  # System overview, Mermaid architecture, hardware contracts, CLI usage
├── pyproject.toml                             # Project metadata, optional extras [metabci, dev]
├── configs/
│   └── default_system.json                    # Default EEG montage, Mode A/B parameters, safety limits
├── docs/
│   ├── PHASE1_ARCHITECTURE_SPEC.md            # (Existing) This spec
│   └── HARDWARE_INTERFACE_CONTRACT.md         # Exact EEG stream & custom stimulator serial/CRC16 protocol spec
├── src/
│   └── bci_tcm_rehab/
│       ├── __init__.py
│       ├── config.py                          # Typed dataclasses & JSON loader/validator for system config
│       ├── types.py                           # Shared domain enums & immutable data models (EEGChunk, MarkerEvent, IntentResult, DeqiAssessment, StimCommand, SafetyStatus, SystemMode, RehabState)
│       ├── brainflow/                         # MetaBCI brainflow-aligned online streaming layer
│       │   ├── __init__.py
│       │   ├── ring_buffer.py                 # Thread-safe RingBuffer for (n_channels, n_samples) + monotonic timestamps
│       │   ├── marker.py                      # Marker / event synchronization queue aligned to sample indices
│       │   ├── workers.py                     # Base ProcessWorker & Mode-specific online workers (MIWorker, DeqiWorker)
│       │   ├── metabci_bridge.py              # Optional runtime bridge to metabci.brainflow when installed
│       │   └── amplifiers/
│       │       ├── __init__.py
│       │       ├── base.py                    # BaseAmplifier (start, stop, recv, register_worker, _detect_event)
│       │       ├── ultramicro_eeg.py          # Lab ultra-micro EEG driver skeleton (configurable montage, packet framing, lead-off/impedance checks)
│       │       └── synthetic_eeg.py           # Physiologically realistic dual-mode EEG simulator (MI ERD, Deqi spectral/coherence shifts, habituation, 50Hz noise, stim artifact)
│       ├── brainda/                           # MetaBCI brainda-aligned signal processing & decoding layer
│       │   ├── __init__.py
│       │   ├── preprocessing.py               # Strictly causal online SOS notch (50Hz) + bandpass filterbank + stim-artifact blanking & signal quality gate
│       │   ├── features.py                    # Causal Welch/FFT bandpower, contralateral ERD, frontal-midline theta, spectral entropy, inter-channel coherence
│       │   └── decoders/
│       │       ├── __init__.py
│       │       ├── mi_intent.py               # Mode A: CSP+LDA (with fit/predict) + zero-calibration contralateral mu/beta ERD fallback + dwell-time hysteresis
│       │       └── deqi_quantifier.py         # Mode B: Personalized baseline normalization + multi-feature Deqi Index D(t) in [0,1] + discomfort/EMG guard + habituation tracker
│       ├── brainstim/                         # MetaBCI brainstim-aligned rehabilitation paradigms
│       │   ├── __init__.py
│       │   └── paradigms.py                   # Trial/block state machines for MI-FES (Rest -> Cue -> Imagery -> Feedback/FES -> ITI) and TEAS-Deqi (Baseline -> Acupoint Stim -> Post-Train Eval -> Rest)
│       ├── control/                           # Closed-loop stimulation policies
│       │   ├── __init__.py
│       │   ├── fes_controller.py              # Mode A: Active-intent -> safe biphasic FES trigger with ramp & refractory cooldown
│       │   └── acupoint_controller.py         # Mode B: Deqi-driven closed-loop TEAS/electroacupuncture controller (sub-threshold ramp, optimal "守气" hold, habituation dense-disperse 2/100Hz shift, over-stim attenuation)
│       ├── stimulator/                        # Custom dual-mode electrical stimulator HAL & safety
│       │   ├── __init__.py
│       │   ├── protocol.py                    # Binary frame encoder/decoder with magic header, seq, mode, payload, CRC16-CCITT
│       │   ├── safety.py                      # Hard medical safety interlock (mode-specific current/PW/freq/charge-per-phase/duration/ramp limits, watchdog heartbeat, latched E-Stop)
│       │   └── driver.py                      # StimulatorDriver + MockStimulatorTransport + SerialStimulatorTransport
│       ├── session/                           # System-level orchestration & state machine
│       │   ├── __init__.py
│       │   └── orchestrator.py                # RehabOrchestrator unifying amplifier, workers, paradigms, controllers, safety interlock, stimulator, and audit logging
│       ├── storage/                           # Clinical & MetaBCI offline data persistence
│       │   ├── __init__.py
│       │   └── recorder.py                    # SessionRecorder writing session_meta.json, events.jsonl, telemetry.jsonl, and eeg_snapshot.npz
│       └── app/
│           ├── __init__.py
│           └── cli.py                         # Runnable CLI to execute Mode A (mi_fes) or Mode B (teas_deqi) end-to-end closed-loop simulations and print concise clinical summaries
└── tests/
    ├── __init__.py
    ├── test_brainflow.py                      # RingBuffer thread-safety, Marker alignment, BaseAmplifier lifecycle, UltraMicro packet parser
    ├── test_preprocessing_causality.py        # Strict causality / zero-future-leakage test, artifact blanking, quality gate
    ├── test_mi_fes_mode.py                    # Mode A: CSP+LDA calibration, ERD fallback, hysteresis, FES controller refractory & ramp
    ├── test_teas_deqi_mode.py                 # Mode B: Baseline calibration, Deqi quantification, habituation -> waveform shift, over-stim/EMG guard -> attenuation
    ├── test_stimulator_safety.py              # CRC16 framing/corruption detection, hard limits, charge-per-phase clamp/reject, watchdog timeout, latched E-Stop
    └── test_orchestrator_e2e.py               # Full end-to-end Mode A & Mode B closed-loop runs + SessionRecorder output verification
```

---

## 3. Core Technical Requirements & Domain Rigor

### 3.1 Default EEG Montage (Ultra-Micro EEG Compatible)
- Default 8-channel stroke-rehabilitation montage (extensible to 16/32ch via config):
  `["Fz", "FCz", "C3", "Cz", "C4", "CP3", "CP4", "Pz"]` at `fs = 250.0 Hz`.
  - Covers bilateral primary sensorimotor cortex (`C3`, `Cz`, `C4`, `CP3`, `CP4`) for Mode A MI ERD/CSP and Mode B somatosensory alpha/mu modulation.
  - Covers frontal-midline (`Fz`, `FCz`, `Cz`) for Mode B Deqi theta engagement and fronto-parietal (`Fz`–`Pz` / `FCz`–`CP3`/`CP4`) coherence.

### 3.2 Strict Causality (Zero Future Leakage)
- `OnlinePreprocessor` MUST use `scipy.signal.sosfilt` with persistent filter states (`zi`) carried across consecutive chunks.
- **Quantitative Gate**: Filtering a signal chunk-by-chunk (e.g., 50-sample chunks) MUST match filtering the full prefix up to the current sample with `max_abs_diff < 1e-10`, and modifying samples strictly after sample index `t` MUST produce **zero** (`0.0`) change in filtered outputs at or before `t`.

### 3.3 Mode A: 脑控肌肉电刺激 (`MI_FES`)
- **Signal Pipeline**: Causal 50 Hz notch + mu (8–13 Hz) & beta (13–30 Hz) bandpass -> quality/artifact gate -> `MIIntentDecoder`.
- **Decoder**:
  - Supports supervised calibration `fit(X_trials, y_labels)` using Regularized Common Spatial Patterns (CSP, pure NumPy/SciPy generalized eigendecomposition) + Regularized LDA.
  - Supports zero-calibration mode using contralateral sensorimotor ERD (`C3`/`C4` mu+beta log-power drop relative to resting baseline).
  - Applies temporal dwell-time hysteresis (`min_consecutive_hits`, `confidence_threshold`) so transient noise spikes cannot falsely trigger FES.
- **Controller (`FESController`)**:
  - Converts confirmed motor intent into a biphasic charge-balanced FES pulse train command (target muscle channel, amplitude mA, pulse width µs, frequency Hz, train duration s, ramp-up/ramp-down s) subject to a mandatory refractory period.

### 3.4 Mode B: 穴位电刺激 + 在线“得气”量化闭环 (`TEAS_DEQI`)
- **Personalized Baseline**: Records resting-state baseline (e.g., 5–10 s in simulation, configurable to 60 s in clinic) to establish per-channel baseline bandpowers and coherence.
- **Deqi Quantifier (`DeqiQuantifier`)**:
  - Evaluates artifact-free inter-pulse / post-train EEG windows.
  - Extracts 4 interpretable neurophysiological sub-scores (each normalized to `[0, 1]`):
    1. `theta_engagement`: frontal-midline theta (4–8 Hz) increase over `Fz`/`FCz`/`Cz`.
    2. `somatosensory_mu_mod`: sensorimotor alpha/mu (8–13 Hz) modulation over `C3`/`Cz`/`C4`/`CP3`/`CP4`.
    3. `spectral_balance`: alpha-to-low-beta / spectral entropy balance.
    4. `functional_connectivity`: fronto-parietal / inter-hemispheric band coherence increase.
  - Plus a **Discomfort / Over-Stimulation Guard** (`discomfort_score`): detects excessive high-beta/gamma (30–45 Hz) EMG surge or amplitude spike. If `discomfort_score` exceeds threshold, state transitions immediately to `OVER_STIMULATED` regardless of other features.
  - Computes weighted `deqi_index` $D(t) \in [0, 1]$ and classifies state into:
    `SUB_THRESHOLD`, `APPROACHING`, `OPTIMAL_DEQI`, `ADAPTED_HABITUATION`, `OVER_STIMULATED`, or `POOR_SIGNAL`.
  - Tracks rolling `deqi_index` history to detect **neural habituation** (sustained drop after reaching `OPTIMAL_DEQI`).
- **Adaptive Acupoint Controller (`AcupointController`)**:
  - Supports standard TCM electroacupuncture waveforms: `CONTINUOUS_LOW_2HZ`, `CONTINUOUS_HIGH_100HZ`, `DENSE_DISPERSE_2_100HZ` (疏密波), `INTERMITTENT` (断续波).
  - Closed-loop rules:
    - `SUB_THRESHOLD` -> bounded step-up in current (e.g., `+0.5 mA` per evaluation cycle, never exceeding safety max).
    - `APPROACHING` -> fine step-up (`+0.25 mA`) or hold.
    - `OPTIMAL_DEQI` -> **守气 (Hold)** current & waveform unchanged.
    - `ADAPTED_HABITUATION` -> switch waveform mode (e.g., to `DENSE_DISPERSE_2_100HZ` or alternate frequency) to break accommodation without escalating current recklessly.
    - `OVER_STIMULATED` -> immediate step-down attenuation (e.g., `-25%` or `-1.0 mA`, floored at safe minimum) and protective hold.
    - `POOR_SIGNAL` -> pause adjustment and hold/attenuate safely.

### 3.5 Custom Dual-Mode Stimulator Protocol & Medical Safety Interlock
- **Binary Protocol (`protocol.py`)**:
  - Deterministic binary frame: `[0xAA, 0x55]` magic + `version (1B)` + `msg_type (1B)` + `seq (2B)` + `payload_len (2B)` + `payload` + `CRC16-CCITT (2B)`.
  - Message types: `PING/HEARTBEAT`, `SET_OUTPUT`, `STOP_OUTPUT`, `ESTOP`, `ACK`, `FAULT`.
  - Must detect corrupted frames, bad CRC, invalid magic, or truncated payloads cleanly with typed exceptions.
- **Safety Interlock (`safety.py`)**:
  - Enforces hard ceilings separately for `MI_FES` (e.g., max `25.0 mA`, max PW `400 µs`, max freq `50 Hz`, max charge/phase `10.0 µC`) and `TEAS_DEQI` (e.g., max `15.0 mA`, max PW `300 µs`, max freq `100 Hz`, max charge/phase `5.0 µC`).
  - Rejects any command violating hard limits or exceeding max current step delta (unless attenuating downward).
  - Watchdog: if heartbeat age exceeds `watchdog_timeout_s`, interlock blocks stimulation and triggers failsafe stop.
  - Latched E-Stop: `trigger_estop(reason)` immediately sends `ESTOP` to driver and rejects all subsequent stimulation commands until `clear_estop(operator_id)` is explicitly invoked.

---

## 4. Quantitative Acceptance Gates

Before finishing, verify all of the following using `/Library/Frameworks/Python.framework/Versions/3.11/bin/python3`:

1. `PYTHONPATH=src python3 -m unittest discover -s tests -v` passes **100%** with zero skipped or failing tests.
2. Causality test confirms `max_abs_diff < 1e-10` between chunked vs prefix filtering and `0.0` leakage from future perturbations.
3. Both CLI end-to-end demos run cleanly and write complete session directories under a temp output path:
   - `PYTHONPATH=src python3 -m bci_tcm_rehab.app.cli --mode mi_fes --duration-s 12 --output-dir /tmp/bci_tcm_smoke_mi`
   - `PYTHONPATH=src python3 -m bci_tcm_rehab.app.cli --mode teas_deqi --duration-s 18 --output-dir /tmp/bci_tcm_smoke_teas`
4. Clean code quality: type annotations throughout, concise docstrings, no unused files or stray artifacts inside the workspace.
