"""Binary regularized CSP/LDA or contralateral log-power ERD."""

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.linalg import eigh
from scipy.special import expit

from ...config import EEGConfig, MIConfig
from ...types import IntentResult, Samples
from ..features import EPS, contralateral_erd, motor_power


class MIIntentDecoder:
    def __init__(self, eeg: EEGConfig = EEGConfig(), cfg: MIConfig = MIConfig()) -> None:
        self.fs = eeg.fs
        self.cfg = cfg
        self.index = eeg.channels.index("C3" if cfg.hand == "right" else "C4")
        self.baseline: Samples | None = None
        self.filters: Samples | None = None
        self.hits = 0

    def calibrate_rest(self, rest: Samples) -> None:
        self.baseline = motor_power(rest, self.fs)
        self.hits = 0

    def _features(self, trials: Samples) -> Samples:
        if self.filters is None:
            raise RuntimeError("CSP is untrained")
        variance = (self.filters @ trials).var(axis=-1) + EPS
        return np.log(variance / variance.sum(axis=-1, keepdims=True))

    def fit(self, X_trials: ArrayLike, y_labels: ArrayLike) -> "MIIntentDecoder":
        """Fit on (trials, channels, samples), with rest=0 and imagery=1."""
        x = np.asarray(X_trials, dtype=float)
        y = np.asarray(y_labels)
        if (
            x.ndim != 3
            or min(x.shape[1:]) < 2
            or y.shape != (len(x),)
            or not np.isfinite(x).all()
            or set(y) != {0, 1}
            or min(np.sum(y == i) for i in (0, 1)) < 2
        ):
            raise ValueError("expected at least two valid trials per class")
        x = x - x.mean(axis=-1, keepdims=True)
        cov = x @ x.transpose(0, 2, 1)
        cov /= np.trace(cov, axis1=1, axis2=2)[:, None, None] + EPS
        n = x.shape[1]
        c0, c1 = [0.95 * cov[y == i].mean(0) + 0.05 * np.eye(n) / n for i in (0, 1)]
        _, vectors = eigh(c1, c0 + c1)
        k = min(2, n // 2)
        self.filters = np.hstack((vectors[:, :k], vectors[:, -k:])).T
        z = self._features(x)
        means = np.stack([z[y == i].mean(0) for i in (0, 1)])
        centered = z - means[y.astype(int)]
        within = centered.T @ centered / (len(x) - 2)
        ridge = 0.1 * np.trace(within) / len(within) + 1e-6
        self.weights = np.linalg.solve(
            0.9 * within + ridge * np.eye(len(within)), means[1] - means[0]
        )
        self.bias = -float(means.mean(0) @ self.weights)
        self.hits = 0
        return self

    def predict(self, X_trials: ArrayLike) -> NDArray[np.int64]:
        """Return supervised class predictions, independent of online dwell."""
        z = self._features(np.asarray(X_trials, dtype=float))
        return np.asarray(z @ self.weights + self.bias >= 0, dtype=np.int64)

    def update(self, window: Samples, good: bool = True) -> IntentResult:
        method = "csp_lda" if self.filters is not None else "erd"
        if not good or not np.isfinite(window).all():
            confidence = 0.0
        elif self.filters is not None:
            confidence = float(expit(self._features(window) @ self.weights + self.bias))
        elif self.baseline is not None:
            erd = contralateral_erd(motor_power(window, self.fs), self.baseline, self.index)
            confidence = float(expit(4 * (erd - 0.85)))
        else:
            raise RuntimeError("resting baseline required")
        self.hits = self.hits + 1 if confidence >= self.cfg.confidence_threshold else 0
        return IntentResult(
            confidence, self.hits >= self.cfg.min_consecutive_hits, self.hits, method
        )
