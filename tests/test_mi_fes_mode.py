from unittest import TestCase

import numpy as np

from bci_tcm_rehab.brainda.decoders.mi_intent import MIIntentDecoder
from bci_tcm_rehab.config import MIConfig
from bci_tcm_rehab.control.fes_controller import FESController
from bci_tcm_rehab.types import IntentResult, Waveform


class MotorTests(TestCase):
    def test_regularized_csp_lda_held_out(self) -> None:
        rng = np.random.default_rng(42)
        labels = np.arange(60) % 2
        x = rng.normal(size=(60, 8, 250))
        x[labels == 0, 2] *= 4
        x[labels == 1, 4] *= 4
        x[:, -1] = x[:, 1]  # rank-deficient montage
        model = MIIntentDecoder().fit(x[:40], labels[:40])
        np.testing.assert_equal(model.predict(x[40:]), labels[40:])
        self.assertEqual(model.update(x[41]).method, "csp_lda")
        with self.assertRaises(ValueError):
            model.fit(x, np.zeros(60))

    def test_contralateral_dwell_and_gate(self) -> None:
        rest = np.random.default_rng(11).normal(size=(8, 500))
        for hand, i in (("right", 2), ("left", 4)):
            decoder = MIIntentDecoder(cfg=MIConfig(hand=hand))
            decoder.calibrate_rest(rest)
            active = rest.copy()
            active[i] *= 0.2
            self.assertFalse(decoder.update(active).confirmed)
            self.assertEqual(decoder.update(rest).consecutive_hits, 0)
            self.assertEqual(
                [decoder.update(active).confirmed for _ in range(3)], [False, False, True]
            )
            self.assertFalse(decoder.update(active, good=False).confirmed)

    def test_biphasic_ramp_and_refractory_after_train(self) -> None:
        ctrl = FESController()
        hit = IntentResult(0.9, True, 3, "erd")
        self.assertIsNone(ctrl.trigger(IntentResult(1, False, 1, "erd"), 0))
        train = ctrl.trigger(hit, 0)
        assert train is not None
        self.assertTrue(train.biphasic)
        self.assertEqual(train.waveform, Waveform.BIPHASIC_FES)
        self.assertEqual((train.ramp_up_s, train.ramp_down_s), (0.2, 0.2))
        self.assertIsNone(ctrl.trigger(hit, 2.99))
        self.assertIsNotNone(ctrl.trigger(hit, 3.0))

    def test_raw_dropout_cannot_mimic_erd(self) -> None:
        from bci_tcm_rehab.brainflow.workers import MIWorker
        from bci_tcm_rehab.types import EEGChunk, MarkerEvent

        worker = MIWorker()
        worker.start()
        rest = np.random.default_rng(19).normal(size=(8, 500))
        worker.put(EEGChunk(rest, np.arange(500) / 250, 0), (MarkerEvent(0, "rest"),))
        worker.calibrate()
        active = rest.copy()
        active[2] = 0
        for start in range(0, 500, 50):
            event = (MarkerEvent(500, "imagery"),) if start == 0 else ()
            worker.put(
                EEGChunk(
                    active[:, start : start + 50], (500 + start + np.arange(50)) / 250, 500 + start
                ),
                event,
            )
        self.assertFalse(worker.good)
        assert worker.intent is not None
        self.assertFalse(worker.intent.confirmed)
        worker.stop()
