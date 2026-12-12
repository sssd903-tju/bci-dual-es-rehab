"""Exploratory baseline-relative Deqi scores for simulated post-train EEG."""

from collections import deque

import numpy as np

from ...config import EEGConfig, TEASConfig
from ...types import DeqiAssessment, DeqiState, Samples
from ..features import EPS, RestFeatures, extract
from ..preprocessing import signal_quality


def unit(value: float) -> float:
    return float(np.clip(value, 0, 1))


class DeqiQuantifier:
    def __init__(self, eeg: EEGConfig = EEGConfig(), cfg: TEASConfig = TEASConfig()) -> None:
        self.eeg = eeg
        self.cfg = cfg
        self.frontal = [eeg.channels.index(s) for s in ("Fz", "FCz", "Cz")]
        self.motor = [eeg.channels.index(s) for s in ("C3", "Cz", "C4", "CP3", "CP4")]
        self.baseline: RestFeatures | None = None
        self.history: deque[float] = deque(maxlen=6)

    def calibrate(self, rest: Samples) -> None:
        if rest.shape[1] < round(self.cfg.baseline_s * self.eeg.fs) or not signal_quality(rest):
            raise ValueError("insufficient clean resting EEG")
        self.baseline = extract(rest, self.eeg.fs, self.eeg.channels)
        self.history.clear()

    def classify(self, score: float) -> DeqiState:
        self.history.append(score)
        if score >= 0.65:
            return DeqiState.OPTIMAL_DEQI
        recent = list(self.history)
        if len(recent) >= 3 and max(recent[:-2]) >= 0.65 and max(recent[-2:]) < 0.45:
            return DeqiState.ADAPTED_HABITUATION
        return DeqiState.APPROACHING if score >= 0.35 else DeqiState.SUB_THRESHOLD

    def assess(self, window: Samples, good: bool = True) -> DeqiAssessment:
        base = self.baseline
        if base is None:
            raise RuntimeError("calibrate resting EEG first")
        if not np.isfinite(window).all() or not window.size:
            return DeqiAssessment(DeqiState.POOR_SIGNAL, 0, 0, 0, 0, 0, 0)
        spike = unit((np.abs(window).max() - 65) / 35)
        if window.shape[1] < round(self.eeg.fs) or not good or not signal_quality(window):
            state = (
                DeqiState.OVER_STIMULATED
                if spike >= self.cfg.discomfort_threshold
                else DeqiState.POOR_SIGNAL
            )
            return DeqiAssessment(state, 0, 0, 0, 0, 0, spike)
        f = extract(window, self.eeg.fs, self.eeg.channels)
        emg = np.max(f.emg / np.maximum(base.emg, 0.25))
        discomfort = max(spike, unit((emg - 4) / 8))
        theta = unit(((f.theta / (base.theta + EPS))[self.frontal].mean() - 1) / 3)
        mu = unit(abs(1 - (f.mu / (base.mu + EPS))[self.motor].mean()) / 0.65)
        ratio = (f.mu.mean() + EPS) / (f.low_beta.mean() + EPS)
        rest_ratio = (base.mu.mean() + EPS) / (base.low_beta.mean() + EPS)
        balance = unit(0.65 * abs(np.log(ratio / rest_ratio)) + abs(f.entropy - base.entropy))
        connectivity = unit((f.connectivity - base.connectivity) / 0.35)
        score = unit(0.35 * theta + 0.30 * mu + 0.15 * balance + 0.20 * connectivity)
        state = (
            DeqiState.OVER_STIMULATED
            if discomfort >= self.cfg.discomfort_threshold
            else self.classify(score)
        )
        return DeqiAssessment(state, score, theta, mu, balance, connectivity, discomfort)
