"""Seeded rhythms, lateralized ERD, evoked response and marked pulse transients."""

import numpy as np
from scipy.signal import lfilter

from ...config import EEGConfig
from ...types import EEGChunk, RehabState, StimCommand, Waveform
from .base import BaseAmplifier


class SyntheticEEG(BaseAmplifier):
    def __init__(
        self, config: EEGConfig = EEGConfig(), seed: int = 42, hand: str = "right"
    ) -> None:
        super().__init__(config)
        self._rng = np.random.default_rng(seed)
        self._index = 0
        self._phase = self._rng.uniform(0, 2 * np.pi, (len(config.channels), 1))
        self._noise = np.zeros_like(self._phase)
        self._target = "C3" if hand == "right" else "C4"
        self.state = RehabState.IDLE
        self._train: StimCommand | None = None
        self._onset = 0
        self._pulses = np.empty(0, dtype=bool)
        self._repeats = 0

    def stimulate(self, command: StimCommand) -> None:
        if self._train and self._train.waveform == command.waveform:
            self._repeats += 1
        else:
            self._repeats = 0
        self._train = command
        self._onset = self._index
        self._pulses = np.zeros(round(command.duration_s * self.config.fs), dtype=bool)
        # Map each pulse to the first sample at or after onset. Compute once
        # per train so a chunk boundary cannot duplicate a pulse.
        rate = command.frequency_hz
        duration_ms = round(command.duration_s * 1000)
        pulse = np.arange((duration_ms * rate + 999) // 1000)
        if command.waveform is Waveform.DENSE_DISPERSE_2_100HZ:
            pulse = pulse[(pulse % rate == 0) | (pulse % rate >= rate // 2)]
        elif command.waveform is Waveform.INTERMITTENT:
            pulse = pulse[pulse % rate == 0]
        samples = np.ceil(pulse * self.config.fs / rate).astype(int)
        self._pulses[samples[samples < self._pulses.size]] = True

    def cancel_train(self) -> None:
        self._train = None
        self._pulses = np.empty(0, dtype=bool)

    def _read(self, n: int) -> EEGChunk:
        names = self.config.channels
        t = (self._index + np.arange(n)) / self.config.fs
        angle = 2 * np.pi * t
        phase = self._phase
        mu = 9 * np.sin(10 * angle + phase)
        beta = 4 * np.sin(19 * angle - phase)
        theta = 3 * np.sin(6 * angle + phase)
        if self.state is RehabState.IMAGERY:
            i = names.index(self._target)
            mu[i] *= 0.18
            beta[i] *= 0.25
        cmd = self._train
        if (
            self.state is RehabState.POST_TRAIN_EVAL
            and cmd
            and self._index - self._onset < round((cmd.duration_s + 1.6) * self.config.fs)
        ):
            gain = np.clip((cmd.current_ma - 1.9) * 1.6, 0, 1)
            gain *= 0.28 ** max(0, self._repeats - 2)
            if cmd.waveform is Waveform.DENSE_DISPERSE_2_100HZ:
                gain = min(1, gain * 1.3)
            for name in ("C3", "Cz", "C4", "CP3", "CP4"):
                mu[names.index(name)] *= 1 - 0.65 * gain
            shared = gain * (9 * np.sin(6 * angle) + 3 * np.sin(7 * angle))
            theta += shared
        white = self._rng.normal(size=(n, len(names))).T
        colored, self._noise = lfilter([1], [1, -0.85], white, zi=self._noise)
        x = mu + beta + theta + 1.5 * white + colored + 1.2 * np.sin(50 * angle)
        mask = np.zeros(n, bool)
        offset = self._index - self._onset
        pulses = self._pulses[offset : offset + n]
        mask[: pulses.size] = pulses
        x[:, mask] += 350
        chunk = EEGChunk(x, t, self._index, mask)
        self._index += n
        return chunk
