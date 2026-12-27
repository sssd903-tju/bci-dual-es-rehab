from tempfile import TemporaryDirectory
from pathlib import Path
import unittest
from dataclasses import replace
import numpy as np
from eeg_bridge.config import load_config
from eeg_bridge.gestures import GESTURES
from eeg_bridge.decoder import MIIntentDecoder, CSPModel, calibrate
from eeg_bridge.brainflow import SyntheticMIEEG
from eeg_bridge.dsp import CausalDSP


class TestDecoder(unittest.TestCase):
    def test_mapping(self):
        cfg = load_config()
        self.assertEqual(
            list(GESTURES),
            [
                "hand_open",
                "full_grasp",
                "pinch_grip",
                "wrist_extension",
                "tripod_grasp",
            ],
        )
        for i, g in enumerate(GESTURES.values(), 1):
            self.assertEqual(cfg.gestures[g.id].channel, i)
            self.assertEqual(g.channel, i)
            self.assertTrue(g.muscle)
            cfg.safety.validate(cfg.gestures[g.id])
        for kwargs in [
            dict(pre_seconds=181),
            dict(dwell=0),
            dict(tau_mi=float("nan")),
            dict(channels=cfg.channels[::-1]),
            dict(gestures={}),
        ]:
            with self.assertRaises(ValueError):
                replace(cfg, **kwargs)

    def test_csp_cv_save_load(self):
        with TemporaryDirectory() as d:
            for g in GESTURES:
                model, stats = calibrate(g, "right")
                self.assertGreater(stats["cv"], 0.75)
                self.assertLess(stats["erd_db"], -4)
                model.save(Path(d) / "model.npz")
                restored = CSPModel.load(Path(d) / "model.npz")
                x = SyntheticMIEEG(g).recv(250).data[None]
                np.testing.assert_allclose(model.predict(x), restored.predict(x))
        with self.assertRaises(ValueError):
            CSPModel().fit(np.ones((3, 250, 8)), [0, 0, 0])

    def test_erd_laterality_dwell_and_dropout(self):
        amp = SyntheticMIEEG(side="left")
        dsp = CausalDSP()
        baseline = dsp.process(amp.recv(250))
        decoder = MIIntentDecoder("left", baseline.powers())
        dsp.process(amp.recv(200, "imagery"))
        block = dsp.process(amp.recv(250, "imagery"))
        self.assertLess(
            MIIntentDecoder("right", baseline.powers()).score(block).confidence, 0.7
        )
        self.assertEqual(
            [decoder.score(block).ready for _ in range(3)], [False, False, True]
        )
        self.assertEqual(decoder.score(baseline).dwell, 0)
        decoder.score(block)
        block.valid[0] = False
        self.assertFalse(decoder.score(block).valid)
        self.assertEqual(decoder.count, 0)
        block.valid[0] = True
        block.clean[:, 0] = 0
        self.assertFalse(decoder.score(block).ready)

    def test_invalid_epochs_and_model_files(self):
        labels = [0, 1] * 4
        for shape in [(8, 0, 8), (8, 250, 1), (7, 250, 8)]:
            with self.assertRaises(ValueError):
                CSPModel.cross_val(np.zeros(shape), labels)
        with TemporaryDirectory() as d:
            path = Path(d) / "model.npz"
            for dtype in (complex, str):
                np.savez(
                    path,
                    filters=np.zeros((8, 4), dtype=dtype),
                    weight=np.zeros(4),
                    bias=0.0,
                )
                with self.assertRaises(ValueError):
                    CSPModel.load(path)
            path.write_bytes(b"")
            with self.assertRaises(ValueError):
                CSPModel.load(path)
            np.savez(path, filters=np.full((8, 4), 1e308), weight=np.ones(4), bias=0.0)
            with self.assertRaises(ValueError):
                CSPModel.load(path).predict(np.ones((1, 250, 8)))
