"""One sample-clocked simulation, serialized controls and bounded SSE replay."""

from collections import deque
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import asdict, dataclass, field, replace
import json
import logging
from pathlib import Path
from threading import Condition, Thread
from time import monotonic, sleep
from typing import Iterator
from uuid import uuid4

import numpy as np

from ..brainflow.workers import MIWorker
from ..config import SystemConfig
from ..session.orchestrator import RehabOrchestrator
from ..stimulator.driver import StimulatorDriver
from ..stimulator.safety import SafetyInterlock
from ..types import RehabState, SystemMode
from .patient_store import PatientStore, points, utc_now


@dataclass
class LiveSession:
    core: RehabOrchestrator
    patient: dict = field(default_factory=dict)
    acupoints: list[str] = field(default_factory=list)
    started_at: str = field(default_factory=utc_now)
    running: bool = False
    paused: bool = False
    ending: bool = False
    blanked: int = 0
    mi_hits: int = 0
    deqi_sum: float = 0
    peak_deqi: float | None = None
    action: str = "等待基线"

    def advance(self) -> None:
        c = self.core
        count = c.assessments
        if c.mode == SystemMode.TEAS_DEQI:
            current, wave = c.teas.current_ma, c.teas.waveform
        chunk = c.step()
        self.blanked += int(np.count_nonzero(chunk.artifact))
        if isinstance(c.worker, MIWorker):
            if (
                c.worker.intent
                and c.worker.intent.consecutive_hits == c.cfg.mi.min_consecutive_hits
            ):
                self.mi_hits += 1
        elif c.assessments != count and c.last_deqi:
            score = c.last_deqi.deqi_index
            self.deqi_sum += score
            self.peak_deqi = max(self.peak_deqi or 0, score)
            if c.teas.paused:
                self.action = "信号不良 · 暂停输出"
            elif c.teas.current_ma < current:
                self.action = "保护降流"
            elif c.teas.current_ma > current:
                self.action = "上调电流"
            elif c.teas.waveform != wave:
                self.action = "切换波形"
            else:
                self.action = "维持参数"
        elif not c.assessments and c.worker.decoder.baseline is not None:
            self.action = "等待评估"

    def metadata(self) -> dict:
        c = self.core
        return dict(
            patient_id=self.patient["id"],
            patient_name=self.patient["name"],
            patient=self.patient,
            started_at=self.started_at,
            session_id=c.log.directory.name,
            target_side=c.cfg.mi.hand,
            acupoints=self.acupoints,
            mi_hits=self.mi_hits,
            mean_deqi=self.deqi_sum / c.assessments if c.assessments else None,
            peak_deqi=self.peak_deqi,
            blanked_samples=self.blanked,
        )

    def frame(self) -> dict:
        c = self.core
        eeg = c.cfg.eeg
        ring = c.amplifier.buffer
        stride = max(1, round(eeg.fs / 62.5))
        frame = dict(
            channels=list(eeg.channels),
            sample_rate=eeg.fs / stride,
            timestamps=[],
            samples_uv=[[] for _ in eeg.channels],
        )
        if len(ring):
            chunk = ring.latest(min(len(ring), round(2 * eeg.fs)))
            # Keep the display grid fixed across short phase-boundary reads.
            index = slice((-chunk.start_index) % stride, None, stride)
            frame.update(
                timestamps=chunk.timestamps[index].tolist(),
                samples_uv=np.nan_to_num(chunk.data[:, index]).round(2).tolist(),
            )
        return frame

    def snapshot(self, guard: SafetyInterlock) -> dict:
        c = self.core
        cfg, mi, eeg = c.cfg, c.cfg.mi, c.cfg.eeg
        active = self.running and not self.ending
        status = c.safety.status if active else guard.status
        latch = guard.status
        is_mi = isinstance(c.worker, MIWorker)
        intent = c.worker.intent if is_mi else None
        deqi = c.last_deqi
        ready = c.worker.decoder.baseline is not None
        phase = c.worker.state
        return dict(
            engine=dict(
                running=self.running,
                paused=self.paused,
                mode=c.mode,
                state=c.state,
                phase=phase,
                session_id=c.log.directory.name if self.patient else "",
                patient_id=self.patient.get("id", ""),
                patient_name=self.patient.get("name", ""),
                elapsed_s=c.now,
                duration_s=c.total / eeg.fs if self.patient else 60,
                sample_index=c.sample,
                trains_delivered=c.trains,
                blanked_samples=self.blanked,
                calibrated=ready,
                quality_ok=c.worker.good,
                trial=c.paradigm.trial,
            ),
            hardware=dict(
                eeg_connected=active,
                eeg_source="synthetic",
                sample_rate=eeg.fs,
                channels=list(eeg.channels),
                max_impedance_kohm=eeg.max_impedance_kohm,
                bad_channels=list(c.amplifier.buffer.latest(1).bad_channels) if c.sample else [],
                stimulator_connected=active,
                stimulator_mode="mock",
                watchdog_ok=status.watchdog_ok and not latch.estop,
                watchdog_timeout_s=cfg.watchdog_timeout_s,
                estop_latched=latch.estop,
                estop_reason=latch.reason if latch.estop else "",
                output_active=active and status.active,
            ),
            mi_fes=dict(
                intent_active=bool(active and not self.paused and intent and intent.confirmed),
                confidence=intent.confidence if intent else 0,
                threshold=mi.confidence_threshold,
                consecutive_hits=intent.consecutive_hits if intent else 0,
                required_hits=mi.min_consecutive_hits,
                target_side=mi.hand,
                fes_channel=mi.channel,
                fes_active=is_mi and active and status.active,
                cooldown_remaining_s=max(0, c.fes.ready_at - c.now) if is_mi and active else 0,
                last_command=asdict(c.last_command) if is_mi and c.last_command else None,
            ),
            teas_deqi=dict(
                baseline_ready=not is_mi and ready,
                baseline_progress=0 if is_mi else min(1, c.now / cfg.teas.baseline_s),
                deqi_index=deqi.deqi_index if deqi else 0,
                deqi_state=deqi.state if deqi else "pending",
                sub_scores={
                    key: getattr(deqi, key, 0)
                    for key in (
                        "theta_engagement",
                        "somatosensory_mu_mod",
                        "spectral_balance",
                        "functional_connectivity",
                    )
                },
                discomfort_score=deqi.discomfort_score if deqi else 0,
                discomfort_threshold=cfg.teas.discomfort_threshold,
                current_ma=cfg.teas.current_ma if is_mi else c.teas.current_ma,
                waveform=cfg.teas.waveform if is_mi else c.teas.waveform,
                action=self.action,
                acupoints=list(self.acupoints),
                evaluations_count=c.assessments,
            ),
            eeg_frame=self.frame(),
            safety_limits={mode.value: asdict(cfg.limits(mode)) for mode in SystemMode},
        )


class BridgeService:
    def __init__(self, root: str | Path = "recordings", config: SystemConfig = SystemConfig()):
        self.root = Path(root)
        self.config = config
        self.patients = PatientStore(self.root / "patients.json")
        self._changed = Condition()
        # Session drivers close on every exit. Keep a separate mock latch across sessions.
        self._guard = SafetyInterlock(StimulatorDriver(), config, simulation_clock=lambda: 0)
        self._live = LiveSession(RehabOrchestrator(SystemMode.MI_FES, config))
        self._thread: Thread | None = None
        self._frames: deque[dict] = deque(maxlen=64)
        self._revision = 0
        self._instance = uuid4().hex
        self._closed = False
        with self._changed:
            self._publish()

    def _publish(self) -> None:
        snapshot = self._live.snapshot(self._guard)
        self._revision += 1
        self._frames.append(dict(snapshot, revision=self._revision, instance_id=self._instance))
        self._changed.notify_all()

    def state(self) -> dict:
        with self._changed:
            return deepcopy(self._frames[-1])

    def stream(self, timeout: float = 5) -> Iterator[dict | None]:
        """Each reader has its own cursor. Slow readers cannot stall acquisition."""
        with self._changed:
            cursor = self._revision - 1
        while True:
            with self._changed:
                self._changed.wait_for(lambda: self._closed or self._revision > cursor, timeout)
                if self._closed:
                    return
                frame = next((f for f in self._frames if f["revision"] > cursor), None)
            if frame:
                cursor = frame["revision"]
            yield frame

    def start(
        self,
        patient_id: str,
        mode: str,
        duration_s: float = 60,
        pace_realtime: bool = True,
        target_side: str | None = None,
        acupoints: list[str] | None = None,
        seed: int = 42,
    ) -> dict:
        with self._changed:
            if self._closed or self._guard.status.estop or self._live.running:
                raise RuntimeError("急停锁定或已有训练在运行")
            patient = self.patients.get(patient_id)
            if patient["archived"]:
                raise ValueError("档案已归档")
            if type(duration_s) not in (float, int) or not 0 < duration_s <= 3600:
                raise ValueError("训练时长应在 0–3600 秒之间")
            if type(seed) is not int or seed < 0 or type(pace_realtime) is not bool:
                raise ValueError("种子或计时参数错误")
            side = patient["affected_side"] if target_side is None else target_side
            preset = patient["acupoint_preset"] if acupoints is None else points(acupoints)
            cfg = replace(self.config, mi=replace(self.config.mi, hand=side))
            c = RehabOrchestrator(SystemMode(mode), cfg, seed)
            c.prepare(duration_s, self.root / patient_id)
            self._live = LiveSession(c, patient, preset, running=True)
            self._thread = Thread(target=self._run, args=(self._live, pace_realtime))
            self._publish()
            self._thread.start()
            return self.state()

    def _run(self, live: LiveSession, paced: bool) -> None:
        c = live.core
        try:
            with self._changed:
                if not live.ending:
                    c.amplifier.start()
            deadline = monotonic()
            while True:
                with self._changed:
                    if live.ending:
                        break
                    if live.paused:
                        self._changed.wait_for(lambda: not live.paused or live.ending)
                        deadline = monotonic()
                        continue
                    if paced:
                        deadline += c.next_count / c.cfg.eeg.fs
                        if self._changed.wait_for(
                            lambda: live.paused or live.ending, max(0, deadline - monotonic())
                        ):
                            continue
                    try:
                        live.advance()
                        self._publish()
                    except Exception as exc:
                        self._fault(live, exc)
                        break
                    if c.sample == c.total:
                        c.state = RehabState.COMPLETED
                        live.ending = True
                        break
                if not paced or monotonic() > deadline + c.next_count / c.cfg.eeg.fs:
                    # Yield outside the lock when fast replay has no pacing wait.
                    sleep(0.000001)
        except Exception as exc:
            with self._changed:
                if not live.ending:
                    self._fault(live, exc)
        finally:
            try:
                # No more steps can run. Compression must not block the control lock.
                c.finish(**live.metadata())
            except Exception as exc:
                logging.exception("Session shutdown failed")
                with self._changed:
                    c.state = RehabState.FAULT
                    self._guard.trigger_estop(str(exc))
            finally:
                with self._changed:
                    live.running = live.paused = False
                    self._publish()

    def _fault(self, live: LiveSession, exc: Exception) -> None:
        live.ending = True
        live.paused = False
        self._guard.trigger_estop(str(exc))
        try:
            live.core.fail(exc)
        finally:
            self._publish()

    @contextmanager
    def _control(self) -> Iterator[LiveSession]:
        """Keep controls atomic with acquisition, including the fault path."""
        with self._changed:
            live = self._live
            if not live.running or live.ending:
                raise RuntimeError("没有运行中的训练")
            try:
                yield live
            except Exception as exc:
                self._fault(live, exc)
                raise

    def pause(self) -> dict:
        with self._control() as live:
            if not live.paused:
                live.core.pause_output()
                live.core.log.event(live.core.sample, "pause")
                live.paused = True
                self._publish()
            return self.state()

    def resume(self) -> dict:
        with self._control() as live:
            if live.paused:
                live.core.safety.heartbeat()
                live.core.log.event(live.core.sample, "resume")
                live.paused = False
                self._publish()
            return self.state()

    def stop(self) -> dict:
        with self._control() as live:
            live.core.safety.stop_output()
            live.core.state = RehabState.STOPPED
            live.ending = True
            live.paused = False
            self._publish()
            thread = self._thread
        thread.join()
        return self.state()

    def estop(self, reason: str = "紧急停止") -> dict:
        if not isinstance(reason, str):
            raise ValueError("急停原因必须为文本")
        with self._changed:
            self._guard.trigger_estop(reason)
            live = self._live
            if live.running and not live.ending:
                live.ending = True
                live.paused = False
                live.core.state = RehabState.ESTOP
                try:
                    live.core.safety.trigger_estop(reason)
                    live.core.log.event(live.core.sample, "estop", reason=reason)
                finally:
                    self._publish()
            else:
                self._publish()
            return self.state()

    def clear_estop(self, operator_id: str) -> dict:
        with self._changed:
            if self._live.running:
                raise RuntimeError("请等待训练结束")
            self._guard.clear_estop(operator_id)
            self._guard.heartbeat()
            self._publish()
            return self.state()

    def wait(self, timeout: float | None = None) -> bool:
        thread = self._thread
        if thread:
            thread.join(timeout)
        return not thread or not thread.is_alive()

    def close(self) -> None:
        with self._changed:
            self._closed = True
            self._changed.notify_all()
            if self._live.running and not self._live.ending:
                self.estop("桥服务关闭")
        self.wait()
        self._guard.close()

    def sessions(self, patient_id: str | None = None) -> list[dict]:
        roots = (
            [self.root / self.patients.get(patient_id)["id"]]
            if patient_id is not None
            else [self.root / p["id"] for p in self.patients.list()]
        )
        rows = []
        for root in roots:
            for path in root.glob("*/session_meta.json"):
                try:
                    meta = json.loads(path.read_text(encoding="utf-8"))
                    if meta.get("patient_id") == root.name and meta.get("started_at"):
                        rows.append(
                            {
                                k: meta[k]
                                for k in (
                                    "session_id",
                                    "patient_id",
                                    "patient_name",
                                    "started_at",
                                    "mode",
                                    "state",
                                    "duration_s",
                                    "samples",
                                    "trains",
                                    "assessments",
                                    "mi_hits",
                                    "mean_deqi",
                                    "peak_deqi",
                                    "target_side",
                                    "acupoints",
                                    "blanked_samples",
                                )
                            }
                        )
                except (OSError, ValueError, KeyError):
                    continue
        return sorted(rows, key=lambda row: row["started_at"], reverse=True)
