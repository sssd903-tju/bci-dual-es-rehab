"""Streaming, zero-initialized SOS filters and causal pulse blanking."""

import numpy as np
from numpy.typing import NDArray
from scipy import signal

from ..types import Samples

BANDS = {"theta": (4, 8), "mu": (8, 13), "beta": (13, 30), "emg": (30, 45)}


def signal_quality(x: Samples, mask: NDArray[np.bool_] | None = None) -> bool:
    """Window gate for dropout, saturation, flat lines and excessive blanking."""
    if mask is not None:
        if mask.mean() > 0.2:
            return False
        x = x[:, ~mask]
    return bool(
        x.size
        and np.isfinite(x).all()
        and np.abs(x).max() < 150
        and np.all(np.ptp(x, axis=1) > 0.1)
    )


class OnlinePreprocessor:
    def __init__(self, fs: float, n_channels: int) -> None:
        self.sos = {"clean": signal.tf2sos(*signal.iirnotch(50, 30, fs=fs))}
        for name, band in BANDS.items():
            self.sos[name] = signal.butter(4, band, fs=fs, btype="bandpass", output="sos")
        self.zi = {key: np.zeros((len(sos), n_channels, 2)) for key, sos in self.sos.items()}
        self._previous = np.zeros(n_channels)

    def _filter(self, key: str, data: Samples) -> Samples:
        y, self.zi[key] = signal.sosfilt(self.sos[key], data, axis=-1, zi=self.zi[key])
        return y

    def process(
        self, data: Samples, artifact: NDArray[np.bool_] | None = None
    ) -> dict[str, Samples]:
        x = np.array(data, dtype=float, copy=True)
        if x.ndim != 2 or x.shape[0] != self._previous.size or not x.size:
            raise ValueError("invalid EEG shape")
        blank = ~np.isfinite(x).all(axis=0)
        if artifact is not None:
            if artifact.shape != blank.shape:
                raise ValueError("invalid artifact mask")
            blank |= artifact
        # Hold the last clean sample, even across consecutive blanked chunks.
        for i in np.flatnonzero(blank):
            x[:, i] = x[:, i - 1] if i else self._previous
        self._previous = x[:, -1].copy()
        clean = self._filter("clean", x)
        return {"clean": clean, **{band: self._filter(band, clean) for band in BANDS}}
