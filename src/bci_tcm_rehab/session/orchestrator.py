"""Deterministic, sample-clock simulation using only the mock output path."""

from dataclasses import asdict, dataclass
from math import isfinite
from pathlib import Path

from ..brainflow.amplifiers.synthetic_eeg import SyntheticEEG
from ..brainflow.workers import DeqiWorker, MIWorker
from ..brainstim.paradigms import MIFESParadigm, Paradigm, TEASDeqiParadigm
from ..config import SystemConfig
from ..control.acupoint_controller import AcupointController
from ..control.fes_controller import FESController
from ..stimulator.driver import MockStimulatorTransport, StimulatorDriver
from ..stimulator.safety import SafetyInterlock
from ..storage.recorder import SessionRecorder
from ..types import DeqiAssessment, MarkerEvent, RehabState, StimCommand, SystemMode


@dataclass(frozen=True)
class SessionSummary:
    mode: SystemMode
    state: RehabState
    duration_s: float
    samples: int
    trains: int
    assessments: int
    last_deqi: DeqiAssessment | None
    directory: str


class RehabOrchestrator:
    def __init__(
        self, mode: SystemMode, config: SystemConfig = SystemConfig(), seed: int = 42
    ) -> None:
        self.mode = SystemMode(mode)
        self.cfg = config
        self.seed = seed
        self.sample = 0
        self.state = RehabState.IDLE
        self.amplifier = SyntheticEEG(config.eeg, seed, config.mi.hand)
        self.paradigm: Paradigm
        self.worker: MIWorker | DeqiWorker
        if self.mode is SystemMode.MI_FES:
            self.paradigm = MIFESParadigm(config)
            self.worker = MIWorker(config)
            self.fes = FESController(config.mi)
        else:
            self.paradigm = TEASDeqiParadigm(config)
            self.worker = DeqiWorker(config)
            self.teas = AcupointController(config)
        self.amplifier.register_worker(self.mode.value, self.worker)
        self.transport = MockStimulatorTransport()
        self.safety = SafetyInterlock(
            StimulatorDriver(self.transport), config, simulation_clock=lambda: self.now
        )
        self.trains = self.assessments = 0
        self.last_deqi: DeqiAssessment | None = None

    @property
    def now(self) -> float:
        return self.sample / self.cfg.eeg.fs

    def _enter(self, available: int) -> None:
        self.state = self.paradigm.state
        self.amplifier.state = self.state
        self.amplifier.marker.push(MarkerEvent(self.sample, self.state.value))
        self.log.event(self.sample, "phase", state=self.state, trial=self.paradigm.trial)
        command: StimCommand | None = None
        if self.state in (RehabState.FEEDBACK, RehabState.ACUPOINT_STIM):
            if available < self.paradigm.remaining:
                self.log.event(self.sample, "incomplete_train_skipped")
                return
            if isinstance(self.worker, MIWorker):
                if self.worker.intent:
                    self.log.event(self.sample, "intent", **asdict(self.worker.intent))
                    command = self.fes.trigger(self.worker.intent, self.now)
            else:
                command = self.teas.command()
        if command:
            self.safety.submit(command)
            self.amplifier.stimulate(command)
            self.trains += 1
            self.log.event(self.sample, "set_output", **asdict(command))

    def _exit_phase(self) -> None:
        if (
            self.state is RehabState.REST and isinstance(self.worker, MIWorker)
        ) or self.state is RehabState.BASELINE:
            self.worker.calibrate()
            self.log.event(self.sample, "baseline_ready")
        elif self.state is RehabState.POST_TRAIN_EVAL and isinstance(self.worker, DeqiWorker):
            self.last_deqi = self.worker.evaluate()
            self.assessments += 1
            self.teas.adjust(self.last_deqi)
            self.log.event(
                self.sample,
                "assessment",
                **asdict(self.last_deqi),
                next_ma=self.teas.current_ma,
                waveform=self.teas.waveform,
                paused=self.teas.paused,
                protective_hold=self.teas.protective_hold,
            )

    def _summary(self) -> SessionSummary:
        return SessionSummary(
            self.mode,
            self.state,
            self.now,
            self.sample,
            self.trains,
            self.assessments,
            self.last_deqi,
            str(self.log.directory),
        )

    def run(self, duration_s: float, output_dir: str | Path) -> SessionSummary:
        if self.state is not RehabState.IDLE:
            raise RuntimeError("sessions are single-use")
        if not isfinite(duration_s) or round(duration_s * self.cfg.eeg.fs) <= 0:
            raise ValueError("expected positive duration")
        total = round(duration_s * self.cfg.eeg.fs)
        self.log = SessionRecorder(output_dir, self.cfg.eeg.channels, self.cfg.eeg.fs)
        try:
            self.amplifier.start()
            while self.sample < total:
                self.safety.heartbeat()
                if not self.paradigm.elapsed:
                    self._enter(total - self.sample)
                n = min(self.cfg.eeg.chunk_samples, self.paradigm.remaining, total - self.sample)
                chunk = self.amplifier.recv(n)
                self.sample += n
                self.log.record(
                    chunk,
                    state=self.state,
                    quality_ok=self.worker.good,
                    safety=asdict(self.safety.status),
                )
                if self.paradigm.advance(n):
                    self._exit_phase()
            self.state = RehabState.COMPLETED
        except BaseException as exc:
            self.state = RehabState.ESTOP if self.safety.status.estop else RehabState.FAULT
            self.safety.trigger_estop(str(exc))
            self.log.event(self.sample, "estop", reason=str(exc))
            raise
        finally:
            try:
                self.safety.close()
                self.log.event(self.sample, "stop_output", state=self.state)
            except Exception as exc:
                self.state = RehabState.FAULT
                self.log.event(self.sample, "shutdown_fault", reason=str(exc))
                raise
            finally:
                self.amplifier.stop()
                self.log.finish(
                    dict(
                        asdict(self._summary()),
                        config=asdict(self.cfg),
                        seed=self.seed,
                        simulation=True,
                    )
                )
        return self._summary()
