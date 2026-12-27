"""All online operations, including blanking and quality masks, are prefix invariant."""

from dataclasses import dataclass
import numpy as np
from scipy.signal import butter, iirnotch, sosfilt, tf2sos
from .brainflow import Packet

BANDS = {"theta": (4, 8), "mu": (8, 13), "beta": (13, 30), "emg": (30, 45)}


@dataclass
class Filtered:
    bands: dict[str, np.ndarray]
    clean: np.ndarray
    valid: np.ndarray
    blank: np.ndarray

    def powers(self):
        return {key: np.mean(x * x, axis=0) for key, x in self.bands.items()}

    def motor(self):
        return self.bands["mu"] + self.bands["beta"]


def window(blocks):
    return Filtered(
        {key: np.concatenate([b.bands[key] for b in blocks]) for key in BANDS},
        *(
            np.concatenate([getattr(b, attr) for b in blocks])
            for attr in ("clean", "valid", "blank")
        ),
    )


class CausalDSP:
    def __init__(self, fs=250, channels=8):
        self.sos = {"notch": tf2sos(*iirnotch(50, 30, fs))}
        self.sos.update(
            {
                k: butter(4, v, btype="bandpass", fs=fs, output="sos")
                for k, v in BANDS.items()
            }
        )
        self.zi = {k: np.zeros((len(v), 2, channels)) for k, v in self.sos.items()}
        self.previous = np.zeros(channels)
        self.flat = np.zeros(channels, dtype=int)
        self.remaining = 0
        self.blank_samples = int(np.ceil(0.008 * fs))

    def _filter(self, key, x):
        y, self.zi[key] = sosfilt(self.sos[key], x, axis=0, zi=self.zi[key])
        return y

    def process(self, p: Packet):
        # A short pulse mask would leave the tail unblanked and could feed NaN
        # into the persistent filters. Check the whole layout before any update.
        if (
            p.data.shape[1:] != self.previous.shape
            or not len(p.data)
            or p.pulses.shape != (len(p.data),)
            or p.bad.shape != self.previous.shape
        ):
            raise ValueError("invalid sample or mask shape")
        x = p.data.astype(float, copy=True)
        valid = np.isfinite(x).all(1) & (np.abs(x) < 150).all(1)
        if p.bad.any():
            valid[:] = False
        blank = np.zeros(len(x), bool)
        for i, pulse in enumerate(p.pulses):
            if pulse:
                self.remaining = self.blank_samples
            if self.remaining:
                blank[i] = True
                self.remaining -= 1
            if blank[i] or not valid[i]:
                x[i] = self.previous
            else:
                # Preserve zero crossings. Detect sustained flat leads across packets.
                self.flat = np.where(x[i] == self.previous, self.flat + 1, 0)
                self.previous = x[i].copy()
                if np.any(self.flat >= 5):
                    valid[i] = False
        clean = self._filter("notch", x)
        return Filtered(
            {k: self._filter(k, clean) for k in BANDS}, clean, valid & ~blank, blank
        )


def good_window(w: Filtered):
    return bool(
        w.valid.all()
        and np.all(np.std(w.clean, axis=0) > 0.1)
        and np.max(w.powers()["emg"]) < 150
    )
