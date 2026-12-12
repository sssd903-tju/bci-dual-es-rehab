"""Features over completed, trailing windows only."""

from dataclasses import dataclass

import numpy as np
from scipy import signal

from ..types import Samples

EPS = 1e-12


def bandpower(x: Samples, fs: float, low: float, high: float) -> Samples:
    freq, psd = signal.welch(x, fs=fs, nperseg=min(x.shape[-1], round(fs)), axis=-1)
    return psd[..., (freq >= low) & (freq < high)].sum(axis=-1) * (freq[1] - freq[0])


def motor_power(x: Samples, fs: float) -> Samples:
    return np.stack([bandpower(x, fs, 8, 13), bandpower(x, fs, 13, 30)])


def contralateral_erd(power: Samples, baseline: Samples, index: int) -> float:
    return float(np.log((baseline[:, index] + EPS) / (power[:, index] + EPS)).mean())


def spectral_entropy(x: Samples, fs: float) -> float:
    f, p = signal.welch(x, fs=fs, nperseg=min(x.shape[-1], round(fs)))
    p = p[..., (f >= 4) & (f < 30)] + EPS
    p /= p.sum(axis=-1, keepdims=True)
    return float(-(p * np.log(p)).sum(axis=-1).mean() / np.log(p.shape[-1]))


def coherence(x: Samples, fs: float, channels: tuple[str, ...]) -> float:
    pairs = (("Fz", "Pz"), ("FCz", "CP3"), ("FCz", "CP4"), ("C3", "C4"))
    a, b = zip(*[(channels.index(i), channels.index(j)) for i, j in pairs])
    n = min(round(fs / 2), x.shape[1] // 2)
    f, c = signal.coherence(x[list(a)], x[list(b)], fs=fs, nperseg=n)
    return float(c[:, (f >= 4) & (f <= 13)].mean())


@dataclass(frozen=True)
class RestFeatures:
    theta: Samples
    mu: Samples
    low_beta: Samples
    emg: Samples
    entropy: float
    connectivity: float


def extract(x: Samples, fs: float, channels: tuple[str, ...]) -> RestFeatures:
    return RestFeatures(
        bandpower(x, fs, 4, 8),
        bandpower(x, fs, 8, 13),
        bandpower(x, fs, 13, 21),
        bandpower(x, fs, 30, 45),
        spectral_entropy(x, fs),
        coherence(x, fs, channels),
    )
