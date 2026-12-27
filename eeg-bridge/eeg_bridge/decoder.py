"""Binary rest versus imagery for one prescribed gesture and side."""

from zipfile import BadZipFile

import numpy as np
from scipy.linalg import eigh
from scipy.special import expit
from .types import IntentResult
from .brainflow import SyntheticMIEEG
from .dsp import CausalDSP, good_window
from .config import MONTAGE
from .gestures import contralateral


class CSPModel:
    def features(self, x):
        return np.log(np.var(np.asarray(x) @ self.filters, axis=1) + 1e-9)

    @staticmethod
    def _epochs(x, y):
        x, y = np.asarray(x, float), np.asarray(y)
        if (
            x.ndim != 3
            or x.shape[1] < 2
            or x.shape[2] != len(MONTAGE)
            or not np.isfinite(x).all()
            or y.shape != (len(x),)
            or set(y) != {0, 1}
            or min(sum(y == i) for i in (0, 1)) < 2
        ):
            raise ValueError("need labeled rest and imagery epochs")
        return x, y

    def fit(self, x, y):
        x, y = self._epochs(x, y)
        centered = x - x.mean(1, keepdims=True)
        cov = centered.transpose(0, 2, 1) @ centered
        cov /= np.trace(cov, axis1=1, axis2=2)[:, None, None] + 1e-9
        a, b = [cov[y == i].mean(0) + 0.01 * np.eye(x.shape[-1]) for i in (0, 1)]
        _, vectors = eigh(b, a + b)
        self.filters = vectors[:, [0, 1, -2, -1]]
        z = self.features(x)
        rest, mi = [z[y == i].mean(0) for i in (0, 1)]
        residual = z - np.where(y[:, None] == 1, mi, rest)
        pooled = residual.T @ residual / (len(z) - 2)
        self.weight = np.linalg.solve(0.9 * pooled + 0.1 * np.eye(4), mi - rest)
        self.bias = -0.5 * (rest + mi) @ self.weight
        return self

    def predict(self, x):
        # Even finite coefficients from a corrupt file can overflow the
        # projection. Reject invalid logits before sigmoid saturation.
        with np.errstate(over="ignore", invalid="ignore"):
            logits = self.features(x) @ self.weight + self.bias
        if not np.isfinite(logits).all():
            raise ValueError("模型预测无效")
        return expit(logits)

    @classmethod
    def cross_val(cls, x, y, folds=4):
        x, y = cls._epochs(x, y)
        if type(folds) is not int or not 2 <= folds <= min(sum(y == i) for i in (0, 1)):
            raise ValueError("insufficient folds")
        parts = [np.array_split(np.flatnonzero(y == i), folds) for i in (0, 1)]
        correct = 0
        for pair in zip(*parts):
            test = np.concatenate(pair)
            train = np.ones(len(y), bool)
            train[test] = False
            model = cls().fit(x[train], y[train])
            correct += np.sum((model.predict(x[test]) >= 0.5) == y[test])
        return float(correct / len(y))

    def save(self, path):
        with open(path, "wb") as f:
            np.savez(f, filters=self.filters, weight=self.weight, bias=self.bias)

    @classmethod
    def load(cls, path):
        model = cls()
        try:
            with np.load(path, allow_pickle=False) as f:
                for name, shape in (
                    ("filters", (len(MONTAGE), 4)),
                    ("weight", (4,)),
                    ("bias", ()),
                ):
                    val = f[name]
                    if (
                        not isinstance(val, np.ndarray)
                        or val.shape != shape
                        or val.dtype.kind != "f"
                        or not np.all(np.isfinite(val))
                    ):
                        raise ValueError("模型损坏")
                    setattr(model, name, val)
        except (BadZipFile, EOFError, TypeError, KeyError, ValueError) as exc:
            raise ValueError("模型损坏") from exc
        return model


def calibrate(gesture, side):
    epochs = []
    labels = []
    power = []
    index = MONTAGE.index(contralateral(side))
    for seed in range(24):
        amp = SyntheticMIEEG(gesture, side, 1000 + seed)
        dsp = CausalDSP()
        dsp.process(amp.recv(250))
        label = seed % 2
        block = dsp.process(amp.recv(375, "imagery" if label else "rest"))
        if not good_window(block):
            raise ValueError("校准质量不足")
        x = block.motor()[-250:]
        epochs.append(x)
        power.append(np.var(x[:, index]))
        labels.append(label)
    contrast = 10 * np.log10(np.mean(power[1::2]) / np.mean(power[::2]))
    return CSPModel().fit(epochs, labels), dict(
        cv=CSPModel.cross_val(epochs, labels),
        erd_db=float(contrast),
        epochs=len(labels),
    )


class MIIntentDecoder:
    def __init__(self, side, baseline, tau=0.7, k=3, model=None):
        self.i = MONTAGE.index(contralateral(side))
        self.baseline = baseline
        self.tau, self.k, self.model = tau, k, model
        self.count = 0

    def reset(self):
        self.count = 0

    def score(self, w):
        if len(w.clean) != 250 or not good_window(w):
            self.reset()
            return IntentResult()
        p = w.powers()
        erd = float(
            np.mean(
                [
                    10
                    * np.log10(
                        (p[b][self.i] + 1e-9) / (self.baseline[b][self.i] + 1e-9)
                    )
                    for b in ("mu", "beta")
                ]
            )
        )
        confidence = float(
            self.model.predict(w.motor()[None])[0] if self.model else expit(-erd - 3)
        )
        self.count = self.count + 1 if confidence >= self.tau else 0
        return IntentResult(confidence, erd, self.count, self.count >= self.k, True)
