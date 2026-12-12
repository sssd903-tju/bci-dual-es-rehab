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
from ..types import DeqiAssessment, EEGChunk, MarkerEvent, RehabState, StimCommand, SystemMode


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
        self.last_command: StimCommand | None = None
        self.interrupted_train = False
        self.restart_teas = False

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
                if self.restart_teas:
                    # STOP resets the interlock's step reference to zero.
                    self.teas.current_ma = min(self.teas.current_ma, self.cfg.teas.current_ma)
                command = self.teas.command()
                if command:
                    self.restart_teas = False
        if command:
            self.safety.submit(command)
            self.amplifier.stimulate(command)
            self.last_command = command
            self.trains += 1
            self.log.event(self.sample, "set_output", **asdict(command))

    def _exit_phase(self) -> None:
        if (
            self.state is RehabState.REST and isinstance(self.worker, MIWorker)
        ) or self.state is RehabState.BASELINE:
            self.worker.calibrate()
            self.log.event(self.sample, "baseline_ready")
        elif self.state is RehabState.POST_TRAIN_EVAL and isinstance(self.worker, DeqiWorker):
            if self.interrupted_train:
                self.interrupted_train = False
                self.log.event(self.sample, "interrupted_assessment_skipped")
                return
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

    def pause_output(self) -> None:
        """Cancel remaining simulated pulses. Never reissue a partial train."""
        active = self.safety.status.active
        self.safety.stop_output()
        if active:
            self.amplifier.cancel_train()
        if self.mode is SystemMode.TEAS_DEQI:
            self.interrupted_train |= active
            self.restart_teas = True

    def prepare(self, duration_s: float, output_dir: str | Path) -> None:
        if self.state is not RehabState.IDLE or hasattr(self, "log"):
            raise RuntimeError("sessions are single-use")
        if not isfinite(duration_s) or round(duration_s * self.cfg.eeg.fs) <= 0:
            raise ValueError("expected positive duration")
        self.total = round(duration_s * self.cfg.eeg.fs)
        self.log = SessionRecorder(output_dir, self.cfg.eeg.channels, self.cfg.eeg.fs)

    @property
    def next_count(self) -> int:
        return min(self.cfg.eeg.chunk_samples, self.paradigm.remaining, self.total - self.sample)

    def step(self) -> EEGChunk:
        """Advance one phase-bounded chunk on the sample clock."""
        n = self.next_count
        if n <= 0:
            raise RuntimeError("session finished")
        self.safety.heartbeat()
        if not self.paradigm.elapsed:
            self._enter(self.total - self.sample)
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
        return chunk

    def fail(self, exc: BaseException) -> None:
        self.state = RehabState.ESTOP if self.safety.status.estop else RehabState.FAULT
        self.safety.trigger_estop(str(exc))
        self.log.event(self.sample, "estop", reason=str(exc))

    def finish(self, **metadata: object) -> None:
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
                    **metadata,
                )
            )

    def run(self, duration_s: float, output_dir: str | Path) -> SessionSummary:
        self.prepare(duration_s, output_dir)
        try:
            self.amplifier.start()
            while self.sample < self.total:
                self.step()
            self.state = RehabState.COMPLETED
        except BaseException as exc:
            self.fail(exc)
            raise
        finally:
            self.finish()
        return self._summary()
