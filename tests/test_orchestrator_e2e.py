from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from bci_tcm_rehab.config import SystemConfig, load_config
from bci_tcm_rehab.session.orchestrator import RehabOrchestrator
from bci_tcm_rehab.stimulator.protocol import MessageType, decode_frame
from bci_tcm_rehab.types import RehabState, SystemMode


class SessionTests(TestCase):
    def setUp(self) -> None:
        tmp = TemporaryDirectory(dir=Path.cwd())
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_default_config_validation(self) -> None:
        cfg = load_config(Path(__file__).resolve().parents[1] / "configs/default_system.json")
        self.assertEqual(cfg, SystemConfig())
        path = self.root / "settings.json"
        for invalid in (
            {"eeg": {"fs": 100}},
            {"teas": {"step_ma": float("nan")}},
            {"mi": {"current_ma": 6}},
            {"teas_limits": {"max_current_ma": 16}},
            {"teas_limits": {"max_frequency_hz": 1}},
            {"fes_limits": {"min_ramp_s": 0.01}},
            {"unexpected": 1},
        ):
            path.write_text(json.dumps(invalid))
            with self.assertRaises(ValueError):
                load_config(path)
        path.write_text('{"teas": {"baseline_s": 60}}')
        self.assertEqual(load_config(path).teas.baseline_s, 60)

    def test_both_modes_and_audit(self) -> None:
        for mode, duration in ((SystemMode.MI_FES, 12), (SystemMode.TEAS_DEQI, 18)):
            session = RehabOrchestrator(mode)
            summary = session.run(duration, self.root)
            self.assertEqual(summary.state, RehabState.COMPLETED)
            self.assertEqual(summary.samples, duration * 250)
            self.assertTrue(session.transport.closed)
            self.assertFalse(session.amplifier.running)
            self.assertEqual(
                decode_frame(session.transport.frames[-1]).msg_type, MessageType.STOP_OUTPUT
            )
            out = Path(summary.directory)
            self.assertEqual(
                {p.name for p in out.iterdir()},
                {"session_meta.json", "events.jsonl", "telemetry.jsonl", "eeg_snapshot.npz"},
            )
            with np.load(out / "eeg_snapshot.npz", allow_pickle=False) as snapshot:
                self.assertEqual(snapshot["data"].shape, (8, duration * 250))
                self.assertTrue(snapshot["artifact"].any())
                np.testing.assert_allclose(snapshot["timestamps"], np.arange(duration * 250) / 250)
            meta = json.loads((out / "session_meta.json").read_text())
            events = [json.loads(s) for s in (out / "events.jsonl").read_text().splitlines()]
            data = [json.loads(s) for s in (out / "telemetry.jsonl").read_text().splitlines()]
            self.assertEqual(meta["mode"], mode)
            self.assertEqual(data[-1]["end"], summary.samples)
            self.assertTrue(all(t["safety"]["watchdog_ok"] for t in data))
            self.assertEqual(events[-1]["kind"], "stop_output")
            commands = [e for e in events if e["kind"] == "set_output"]
            self.assertEqual(len(commands), summary.trains)
            if mode is SystemMode.MI_FES:
                self.assertEqual([c["time_s"] for c in commands], [4.6, 10.8])
                self.assertTrue(all(e["confirmed"] for e in events if e["kind"] == "intent"))
            else:
                self.assertEqual(summary.assessments, 4)
                self.assertEqual([c["current_ma"] for c in commands[:3]], [2, 2.5, 2.5])
                self.assertTrue(all(c["time_s"] >= 5 for c in commands))

    def test_habituation_drives_output(self) -> None:
        session = RehabOrchestrator(SystemMode.TEAS_DEQI)
        result = session.run(24, self.root)
        events = (Path(result.directory) / "events.jsonl").read_text().splitlines()
        self.assertTrue(any("adapted_habituation" in e for e in events))
        self.assertTrue(any("set_output" in e and "dense_disperse" in e for e in events))

    def test_partial_phase_and_nondivisible_chunks(self) -> None:
        cfg = SystemConfig()
        cfg = replace(cfg, eeg=replace(cfg.eeg, chunk_samples=37))
        session = RehabOrchestrator(SystemMode.MI_FES, cfg)
        summary = session.run(4.92, self.root)
        self.assertEqual(summary.samples, 1230)
        self.assertEqual(summary.trains, 0)

    def test_fault_stops_and_preserves_audit(self) -> None:
        session = RehabOrchestrator(SystemMode.MI_FES)
        with patch.object(session.amplifier, "recv", side_effect=OSError("lost EEG")):
            with self.assertRaises(OSError):
                session.run(12, self.root)
        self.assertTrue(session.safety.status.estop)
        self.assertEqual(session.state, RehabState.FAULT)
        self.assertEqual(decode_frame(session.transport.frames[-2]).msg_type, MessageType.ESTOP)
        self.assertIn("lost EEG", (session.log.directory / "events.jsonl").read_text())

    def test_unacknowledged_shutdown_cannot_report_completed(self) -> None:
        session = RehabOrchestrator(SystemMode.MI_FES)
        with patch.object(
            session.safety.driver, "stop_output", side_effect=TimeoutError("timeout")
        ):
            with self.assertRaises(TimeoutError):
                session.run(0.2, self.root)
        self.assertTrue(session.transport.closed)
        meta = json.loads((session.log.directory / "session_meta.json").read_text())
        self.assertEqual(meta["state"], "fault")
