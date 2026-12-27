"""One 25-sample transaction per tick. The service serializes all mutations."""

from collections import deque
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path
from uuid import uuid4
import numpy as np
from .brainflow import SyntheticMIEEG, Marker, RingBuffer
from .config import load_config, number
from .decoder import MIIntentDecoder
from .dsp import CausalDSP, window, good_window
from .eeg_checkpoint import extract, handoff, emg
from .patient_store import save_json
from .stimulator import SafetyInterlock, MockDriver
from .types import IntentResult, ProtocolArm, GestureId, BlockPhase as Phase

TRIAL = (
    (Phase.REST, 10),
    (Phase.CUE, 8),
    (Phase.IMAGERY, 20),
    (Phase.FEEDBACK, 10),
    (Phase.ITI, 8),
)
LABELS = dict(
    pre_resting="EEG0 基线采集",
    rest="试次静息",
    cue="动作提示",
    imagery="运动想象",
    feedback="动作反馈",
    iti="试次间隔",
    post_resting="提取 EEG1",
    complete="训练完成",
    aborted="训练终止",
)


class SessionEngine:
    def __init__(self, root, cfg=None):
        self.cfg = cfg or load_config()
        self.root = Path(root)
        self.phase = Phase.IDLE
        self.session_id = ""
        self.patient_id = ""
        self.events = []
        self.trials = []
        self.paused = False
        self.trial = self.ticks = self.total = self.elapsed = self.duration = 0
        self.mi = IntentResult()
        self.interlock = SafetyInterlock(
            MockDriver(), self.cfg.safety, lambda: self.elapsed / 10
        )
        self.plan = None
        self._source(SyntheticMIEEG())

    def _source(self, amp):
        self.amp = amp
        self.ring = RingBuffer(500)
        self.dsp = CausalDSP()
        self.recent = deque(maxlen=10)
        self.packet = None
        self.quality = False
        self.blank = 0
        self.topo = [0.0] * 8

    @property
    def running(self):
        return self.phase not in (Phase.IDLE, Phase.COMPLETE, Phase.ABORTED)

    def start(
        self,
        patient,
        gesture_id,
        protocol_arm="arm_a_active",
        trials=None,
        pre_seconds=None,
        post_seconds=None,
        fes=None,
        model=None,
    ):
        if self.running or self.interlock.latched or patient.archived:
            raise ValueError("当前不可开始训练")
        arm = ProtocolArm(protocol_arm)
        gesture = GestureId(gesture_id)
        cfg = self.cfg
        count = number(cfg.trials if trials is None else trials, 1, 100, True)
        pre = number(
            cfg.pre_seconds if pre_seconds is None else pre_seconds, 1, 180, True
        )
        post = number(
            cfg.post_seconds if post_seconds is None else post_seconds, 1, 180, True
        )
        if fes is None:
            fes = {}
        if not isinstance(fes, dict) or set(fes) - {
            "current_ma",
            "frequency_hz",
            "width_us",
        }:
            raise ValueError("刺激参数错误")
        cmd = replace(cfg.gestures[gesture], **fes)
        cfg.safety.validate(cmd)
        session_id = datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid4().hex[:8]
        directory = self.root / patient.patient_id / session_id
        directory.mkdir(parents=True)
        self.directory = directory
        self.session_id = session_id
        self.patient_id = patient.patient_id
        self.side = patient.affected_side
        self.gesture, self.arm, self.cmd, self.model = gesture, arm, cmd, model
        self.plan = dict(
            patient_id=self.patient_id,
            session_id=session_id,
            affected_side=self.side,
            gesture_id=gesture,
            protocol_arm=arm,
            trials=count,
            pre_seconds=pre,
            post_seconds=post,
            fes=asdict(cmd),
            decoder="CSP + LDA" if model else "ERD",
            started_at=datetime.now().astimezone().isoformat(timespec="seconds"),
        )
        self._source(SyntheticMIEEG(gesture, self.side))
        self.trials = []
        self.events = []
        self.raw = []
        self.pulses = []
        self.checkpoint = []
        self.trial = self.elapsed = self.blank = 0
        self.paused = False
        self.cooldown = 0
        self.mi = IntentResult()
        steps = [(Phase.PRE, pre * 10), *TRIAL * count, (Phase.POST, post * 10)]
        self.total = sum(t for _, t in steps)
        self.steps = deque(steps)
        self._next()
        self._authorize()

    def _authorize(self):
        try:
            self.interlock.heartbeat()
        except Exception:
            self._record_abort("心跳应答失败")
            raise

    def _mark(self, label):
        self.events.append(Marker(self.elapsed * 25, label, self.trial))

    def _next(self):
        if not self.steps:
            self.interlock.stop()
            report = handoff(
                self.patient_id,
                self.session_id,
                self.arm,
                self.gesture,
                self.side,
                self.pre,
                self.post,
                self.trials,
            )
            self._mark(LABELS[Phase.COMPLETE])
            try:
                self._save("complete", report)
            except Exception:
                self.events.pop()
                raise
            self.phase = Phase.COMPLETE
            return
        self.phase, self.duration = self.steps.popleft()
        self.ticks = 0
        if self.phase == Phase.REST:
            self.trial += 1
            self.scores = []
            self.mi = IntentResult()
        self._mark(LABELS[self.phase])
        if self.phase == Phase.IMAGERY:
            self.imagery_start = self.elapsed
        if self.phase == Phase.FEEDBACK:
            latency_ms = (self.elapsed - self.imagery_start) * 100
            hit = self.mi.ready and self.elapsed >= self.cooldown and self.quality
            if hit:
                self.interlock.submit(self.cmd)
                self.cooldown = (
                    self.elapsed + self.duration + self.cfg.refractory_seconds * 10
                )
                self.stim_start = self.elapsed * 25
                self._mark(f"模拟刺激确认 · CH{self.cmd.channel}")
            else:
                self._mark("未触发刺激")
            valid = [s for s in self.scores if s.valid]
            self.trials.append(
                dict(
                    trial=self.trial,
                    hit=hit,
                    trains=int(hit),
                    latency_ms=latency_ms if hit else None,
                    confirmed_ms=(
                        latency_ms - (self.mi.dwell - self.cfg.dwell) * 100
                        if hit
                        else None
                    ),
                    erd_db=float(np.mean([s.erd_db for s in valid])) if valid else 0.0,
                    confidence=(
                        float(np.mean([s.confidence for s in valid])) if valid else 0.0
                    ),
                    emg_tension=float(
                        np.mean(window(self.recent).powers()["emg"])
                        / (emg(self.pre.bandpowers) + 1e-9)
                    ),
                    valid_windows=len(valid),
                )
            )
        elif self.phase in (Phase.ITI, Phase.POST):
            self.mi = IntentResult()
            self.topo = [0.0] * 8

    def _save(self, status, report=None):
        np.savez_compressed(
            self.directory / "eeg.npz",
            uv=np.asarray(self.raw).reshape(-1, 8),
            pulses=np.asarray(self.pulses, dtype=bool).reshape(-1),
            channels=self.cfg.channels,
            fs=self.cfg.fs,
        )
        handoff_path = self.directory / "eeg1_handoff.json"
        if report:
            save_json(handoff_path, asdict(report))
        try:
            save_json(
                self.directory / "session.json",
                self.plan
                | dict(
                    status=status,
                    results=self.trials,
                    events=list(map(asdict, self.events)),
                ),
            )
        except Exception:
            if report:
                handoff_path.unlink(missing_ok=True)
            raise

    def _interrupt_feedback(self):
        if (
            self.phase == Phase.FEEDBACK
            and self.trials
            and self.trials[-1]["trial"] == self.trial
            and self.trials[-1]["hit"]
        ):
            self.trials[-1]["interrupted"] = True

    def pause(self):
        if not self.running or self.paused:
            raise ValueError("不可暂停")
        try:
            self.interlock.stop()
        except Exception:
            self._record_abort("暂停时停止应答失败")
            raise
        self.paused = True
        self._mark("暂停 · 停止输出")
        self._interrupt_feedback()
        if self.phase == Phase.IMAGERY:
            self.decoder.reset()
            self.recent.clear()
            self.mi = IntentResult()
            self.quality = False
            self.topo = [0.0] * 8

    def resume(self):
        if not self.paused:
            raise ValueError("未暂停")
        self._authorize()
        self.paused = False
        self._mark("继续训练")

    def _record_abort(self, reason):
        self._interrupt_feedback()
        self.paused = False
        self.phase = Phase.ABORTED
        self.mi = IntentResult()
        self.topo = [0.0] * 8
        self._mark(reason)
        self._save("aborted")

    def abort(self, reason="手动终止", emergency=False):
        try:
            if emergency:
                self.interlock.estop()
            elif self.running:
                self.interlock.stop()
        finally:
            # A missing stop ACK latches the interlock. It must not leave the
            # session running or allow the next tick to resume acquisition.
            if self.running:
                self._record_abort(reason)

    def tick(self):
        if self.paused:
            return
        active = self.running
        heartbeat_ticks = max(1, int(self.cfg.safety.watchdog_s * 4))
        if active and self.elapsed % heartbeat_ticks == 0:
            self.interlock.heartbeat()
        hz = self.cmd.frequency_hz if active and self.interlock.status().active else 0
        p = self.amp.recv(25, self.phase, hz, self.stim_start if hz else 0)
        self.packet = p
        p.bad |= (
            (p.impedance > self.cfg.impedance_kohm)
            | ~np.isfinite(p.impedance)
            | (p.impedance < 0)
        )
        self.ring.append(p)
        b = self.dsp.process(p)
        self.blank += int(b.blank.sum())
        self.recent.append(b)
        w = window(self.recent)
        self.quality = len(self.recent) == 10 and good_window(w)
        if not active:
            return
        self.raw.append(p.data)
        self.pulses.append(p.pulses)
        self.elapsed += 1
        self.ticks += 1
        if hz and (
            p.bad.any() or not np.isfinite(p.data).all() or (~b.valid & ~b.blank).any()
        ):
            self.abort("反馈期导联或采样异常")
            return
        if self.phase in (Phase.PRE, Phase.POST):
            self.checkpoint.append(b)
        if self.phase == Phase.IMAGERY and self.ticks >= 10:
            self.mi = self.decoder.score(w)
            self.scores.append(self.mi)
            self.topo = (
                (
                    10
                    * np.log10(
                        (w.powers()["mu"] + 1e-9) / (self.decoder.baseline["mu"] + 1e-9)
                    )
                )
                .round(2)
                .tolist()
                if self.quality
                else [0.0] * 8
            )
        elif self.phase != Phase.FEEDBACK:
            self.topo = [0.0] * 8
        if self.ticks < self.duration:
            return
        if self.phase in (Phase.PRE, Phase.POST):
            full = window(self.checkpoint)
            self.checkpoint.clear()
            try:
                summary = extract(full)
            except ValueError:
                self.abort("静息窗质量不足")
                return
            if self.phase == Phase.PRE:
                self.pre = summary
            else:
                self.post = summary
        elif self.phase == Phase.REST:
            if not self.quality:
                self.abort("基线信号异常")
                return
            self.decoder = MIIntentDecoder(
                self.side, w.powers(), self.cfg.tau_mi, self.cfg.dwell, self.model
            )
        self._next()

    def snapshot(self):
        p = self.packet
        return dict(
            session_id=self.session_id,
            patient_id=self.patient_id,
            plan=self.plan,
            phase=self.phase,
            running=self.running,
            paused=self.paused,
            trial=self.trial,
            elapsed=self.elapsed,
            total=self.total,
            remaining=max(0, self.duration - self.ticks) if self.running else 0,
            mi=asdict(self.mi),
            safety=asdict(self.interlock.status()),
            events=list(map(asdict, self.events[-30:])),
            hits=sum(t["hit"] for t in self.trials),
            eeg=dict(
                quality=self.quality,
                blank=self.blank,
                topo=self.topo,
                end=self.amp.first,
                samples=(
                    np.nan_to_num(
                        self.ring.last(min(100, self.ring.count)),
                        nan=0.0,
                        posinf=0.0,
                        neginf=0.0,
                    )
                    .round(2)
                    .tolist()
                    if self.ring.count
                    else []
                ),
                impedance=(
                    [
                        round(float(z), 1) if np.isfinite(z) else None
                        for z in p.impedance
                    ]
                    if p
                    else []
                ),
                bad=p.bad.tolist() if p else [],
            ),
        )
