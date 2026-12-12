from dataclasses import replace
from unittest import TestCase

import numpy as np

from bci_tcm_rehab.brainda.decoders.deqi_quantifier import DeqiQuantifier
from bci_tcm_rehab.config import SystemConfig, TEASConfig
from bci_tcm_rehab.control.acupoint_controller import AcupointController
from bci_tcm_rehab.types import DeqiAssessment, DeqiState as State, Waveform


def result(state: State) -> DeqiAssessment:
    return DeqiAssessment(state, 0, 0, 0, 0, 0, 0)


class DeqiTests(TestCase):
    def setUp(self) -> None:
        self.q = DeqiQuantifier()
        t = np.arange(1250) / 250
        self.rest = np.random.default_rng(2).normal(size=(8, 1250)) + 8 * np.sin(20 * np.pi * t)
        self.q.calibrate(self.rest)
        self.engaged = self.rest[:, :500].copy()
        self.engaged[2:7] *= 0.3
        self.engaged += 10 * np.sin(12 * np.pi * t[:500])

    def test_personalized_features_and_quality(self) -> None:
        self.assertEqual(self.q.assess(self.rest).state, State.SUB_THRESHOLD)
        a = self.q.assess(self.engaged)
        self.assertEqual(a.state, State.OPTIMAL_DEQI)
        for score in (
            a.deqi_index,
            a.theta_engagement,
            a.somatosensory_mu_mod,
            a.spectral_balance,
            a.functional_connectivity,
            a.discomfort_score,
        ):
            self.assertTrue(0 <= score <= 1)
        self.assertEqual(self.q.assess(self.engaged, False).state, State.POOR_SIGNAL)
        with self.assertRaises(ValueError):
            self.q.calibrate(self.rest[:, :50])

    def test_emg_and_spike_override_and_hold(self) -> None:
        emg = self.engaged + 15 * np.sin(2 * np.pi * 38 * np.arange(500) / 250)
        spike = self.engaged.copy()
        spike[0, 30] = 250
        for x in (emg, spike):
            ctrl = AcupointController()
            a = self.q.assess(x)
            self.assertEqual(a.state, State.OVER_STIMULATED)
            ctrl.adjust(a)
            self.assertEqual(ctrl.current_ma, 1.5)
            ctrl.adjust(result(State.SUB_THRESHOLD))
            self.assertEqual(ctrl.current_ma, 1.5)

    def test_accommodation_and_waveform(self) -> None:
        ctrl = AcupointController()
        self.q.assess(self.engaged)
        self.assertEqual(self.q.assess(self.rest).state, State.SUB_THRESHOLD)
        a = self.q.assess(self.rest)
        self.assertEqual(a.state, State.ADAPTED_HABITUATION)
        ctrl.adjust(a)
        self.assertEqual(ctrl.current_ma, 2)
        self.assertEqual(ctrl.waveform, Waveform.DENSE_DISPERSE_2_100HZ)
        ctrl.adjust(result(State.POOR_SIGNAL))
        self.assertIsNone(ctrl.command())

    def test_bounded_steps_and_four_waveforms(self) -> None:
        for wave in Waveform:
            if wave is Waveform.BIPHASIC_FES:
                continue
            ctrl = AcupointController(replace(SystemConfig(), teas=TEASConfig(waveform=wave)))
            ctrl.adjust(result(State.APPROACHING))
            self.assertEqual(ctrl.current_ma, 2.25)
            ctrl.adjust(result(State.OPTIMAL_DEQI))
            self.assertEqual((ctrl.current_ma, ctrl.waveform), (2.25, wave))
            for _ in range(32):
                ctrl.adjust(result(State.SUB_THRESHOLD))
            self.assertEqual(ctrl.current_ma, 15)
