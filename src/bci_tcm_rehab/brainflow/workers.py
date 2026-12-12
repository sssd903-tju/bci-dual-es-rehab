"""Synchronous worker lifecycle and phase-local windows with continuous DSP."""

from abc import ABC, abstractmethod

import numpy as np

from ..brainda.decoders.deqi_quantifier import DeqiQuantifier
from ..brainda.decoders.mi_intent import MIIntentDecoder
from ..brainda.preprocessing import OnlinePreprocessor, signal_quality
from ..config import SystemConfig
from ..types import DeqiAssessment, EEGChunk, IntentResult, MarkerEvent, RehabState, Samples
from .ring_buffer import RingBuffer


class ProcessWorker(ABC):
    """Native backpressure: put completes before the next acquisition."""

    def __init__(self) -> None:
        self.running = False

    def start(self) -> None:
        if not self.running:
            self.pre()
            self.running = True

    def stop(self) -> None:
        if self.running:
            self.running = False
            self.post()

    def pre(self) -> None:
        """Initialize the consumer."""

    def post(self) -> None:
        """Release consumer resources."""

    def put(self, chunk: EEGChunk, events: tuple[MarkerEvent, ...] = ()) -> None:
        if not self.running:
            raise RuntimeError("worker stopped")
        self.consume(chunk, events)

    @abstractmethod
    def consume(self, chunk: EEGChunk, events: tuple[MarkerEvent, ...]) -> None:
        """Handle data and matching events."""


class WindowWorker(ProcessWorker):
    def __init__(self, cfg: SystemConfig) -> None:
        super().__init__()
        self.cfg = cfg
        self.state = RehabState.IDLE
        self.fs = cfg.eeg.fs
        self.dsp = OnlinePreprocessor(self.fs, len(cfg.eeg.channels))
        self.history = RingBuffer(
            len(cfg.eeg.channels), round(max(3, cfg.teas.baseline_s) * self.fs)
        )
        self.raw = RingBuffer(len(cfg.eeg.channels), round(self.fs))
        self.phase_samples = 0
        self.good = True

    def consume(self, chunk: EEGChunk, events: tuple[MarkerEvent, ...]) -> None:
        for event in events:
            try:
                phase = RehabState(event.label)
            except ValueError:
                continue
            if event.sample_index != chunk.start_index:
                raise ValueError("split acquisition at phase transitions")
            self.state = phase
            self.phase_samples = 0
            self.good = True
        self.raw.append(chunk)
        filtered = self.dsp.process(chunk.data, chunk.artifact)
        data = self.select(filtered)
        self.history.append(
            EEGChunk(data, chunk.timestamps, chunk.start_index, chunk.artifact, chunk.bad_channels)
        )
        self.phase_samples += data.shape[1]
        self.good &= bool(
            not chunk.bad_channels
            and not chunk.artifact.any()
            and np.isfinite(chunk.data).all()
            and np.abs(chunk.data).max() < 150
        )
        # A disconnected lead can still show residual bandpass filter ringing.
        if self.good and self.phase_samples >= self.raw.capacity:
            self.good = signal_quality(self.raw.latest().data)
        self.on_data()

    def select(self, filtered: dict[str, Samples]) -> Samples:
        return filtered["clean"]

    def on_data(self) -> None:
        """Optional within-phase inference."""

    def window(self, count: int | None = None) -> Samples:
        return self.history.latest(count or self.phase_samples).data


class MIWorker(WindowWorker):
    def __init__(self, cfg: SystemConfig = SystemConfig()) -> None:
        super().__init__(cfg)
        self.decoder = MIIntentDecoder(cfg.eeg, cfg.mi)
        self.intent: IntentResult | None = None

    def select(self, filtered: dict[str, Samples]) -> Samples:
        return filtered["mu"] + filtered["beta"]

    def on_data(self) -> None:
        if self.state is not RehabState.IMAGERY:
            self.intent = None
            self.decoder.hits = 0
        elif self.phase_samples >= round(self.fs):
            x = self.window(round(self.fs))
            self.intent = self.decoder.update(x, self.good and signal_quality(x))

    def calibrate(self) -> None:
        x = self.window()
        if not self.good or not signal_quality(x):
            raise ValueError("invalid rest window")
        self.decoder.calibrate_rest(x)


class DeqiWorker(WindowWorker):
    def __init__(self, cfg: SystemConfig = SystemConfig()) -> None:
        super().__init__(cfg)
        self.decoder = DeqiQuantifier(cfg.eeg, cfg.teas)

    def calibrate(self) -> None:
        if not self.good:
            raise ValueError("invalid baseline")
        self.decoder.calibrate(self.window())

    def evaluate(self) -> DeqiAssessment:
        if self.state is not RehabState.POST_TRAIN_EVAL:
            raise RuntimeError("evaluate only after a train")
        return self.decoder.assess(self.window(), self.good)
