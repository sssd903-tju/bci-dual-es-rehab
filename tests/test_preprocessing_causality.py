from unittest import TestCase

import numpy as np
from scipy.signal import sosfilt

from bci_tcm_rehab.brainda.preprocessing import OnlinePreprocessor, signal_quality


class CausalityTests(TestCase):
    def test_all_prefixes_and_future_perturbations(self) -> None:
        x = np.random.default_rng(17).normal(size=(8, 1037))
        dsp = OnlinePreprocessor(250, 8)
        worst = 0.0
        for start in range(0, x.shape[1], 50):
            end = start + 50
            result = dsp.process(x[:, start:end])
            prefix = sosfilt(dsp.sos["clean"], x[:, :end])
            for name, y in result.items():
                reference = prefix if name == "clean" else sosfilt(dsp.sos[name], prefix)
                worst = max(worst, float(np.abs(y - reference[:, start:]).max()))
        self.assertLess(worst, 1e-10)
        original = OnlinePreprocessor(250, 8).process(x)
        leakage = 0.0
        for t in (0, 49, 50, 425, 1023):
            changed = x.copy()
            changed[:, t + 1 :] += 1e6
            after = OnlinePreprocessor(250, 8).process(changed)
            for name, y in original.items():
                leakage = max(leakage, float(np.abs(y[:, : t + 1] - after[name][:, : t + 1]).max()))
        self.assertEqual(leakage, 0.0)
        print(f"max_abs_diff={worst}, future_leakage={leakage}")

    def test_blanking_across_chunks(self) -> None:
        x = np.random.default_rng(1).normal(size=(8, 100))
        mask = np.zeros(100, bool)
        mask[48:57] = True
        x[:, mask] = 5000
        self.assertFalse(signal_quality(x))
        self.assertTrue(signal_quality(x, mask))
        dsp = OnlinePreprocessor(250, 8)
        a = dsp.process(x[:, :50], mask[:50])
        b = dsp.process(x[:, 50:], mask[50:])
        x[:, mask] = x[:, 47:48]
        for k, y in OnlinePreprocessor(250, 8).process(x).items():
            np.testing.assert_array_equal(np.hstack((a[k], b[k])), y)

    def test_dropout_and_notch(self) -> None:
        x = np.sin(2 * np.pi * 50 * np.arange(1000) / 250)[None, :]
        y = OnlinePreprocessor(250, 1).process(x)["clean"]
        self.assertLess(y[:, -100:].std(), 1e-5)
        self.assertFalse(signal_quality(x, np.ones(1000, bool)))
        self.assertFalse(signal_quality(np.zeros_like(x)))
        x[0, 10] = np.nan
        self.assertFalse(signal_quality(x))
        self.assertTrue(np.isfinite(OnlinePreprocessor(250, 1).process(x)["clean"]).all())
