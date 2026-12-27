import unittest
import json
import tempfile
import io
from dataclasses import asdict, replace
from unittest.mock import patch
import numpy as np
from eeg_bridge.server import Service, handler, sse, static_file
from eeg_bridge.eeg_checkpoint import handoff
from eeg_bridge.patient_store import save_json
from eeg_bridge.modes.teas_deqi_contract import TeasDeqiContract, load_handoff
from eeg_bridge.types import BlockPhase as Phase, ProtocolArm
from eeg_bridge.stimulator import Message


class TestService(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.service = Service(root.name)
        self.e = self.service.engine
        self.patient = self.service.store.get("P001")
        self.key = dict(patient_id="P001", gesture_id="pinch_grip")
        self.plan = self.key | dict(
            protocol_arm="arm_c_block1_active", trials=2, pre_seconds=2, post_seconds=2
        )

    def post(self, path, body=None, expected=200):
        code, result = self.service.dispatch("POST", "/api/" + path, body or {})
        self.assertEqual(code, expected, result)
        return result

    def run_until(self, phase):
        for i in range(self.e.total + 1):
            if self.e.phase == phase:
                return
            self.service.tick()
        self.fail(f"expected {phase}, got {self.e.phase}")

    def test_eeg0_mi_fes_eeg1(self):
        self.post("session/start", self.plan)
        self.assertEqual(self.e.phase, Phase.PRE)
        self.run_until(Phase.COMPLETE)
        path = self.service.store.root / "P001" / self.e.session_id
        report = json.loads((path / "eeg1_handoff.json").read_text())
        self.assertEqual(report["schema_version"], "eeg1_handoff.v1")
        self.assertEqual(report["protocol_arm"], "arm_c_block1_active")
        for key in ["eeg0_summary", "eeg1_summary"]:
            data = report[key]
            self.assertEqual(data["samples"], 500)
            self.assertEqual(set(data["bandpowers"]), {"mu", "beta", "theta", "emg"})
            self.assertEqual(len(data["bandpowers"]["mu"]), 8)
            self.assertGreater(data["quality"], 0.9)
        metrics = report["mi_fes_metrics"]
        self.assertEqual(metrics["trials_total"], 2)
        self.assertEqual(metrics["trains_delivered"], 2)
        self.assertEqual(metrics["trigger_rate"], 1)
        self.assertLess(metrics["mean_erd_db"], -4)
        self.assertEqual(
            set(report["delta_eeg1_minus_eeg0"]),
            {
                "contralateral_mu_change_db",
                "bilateral_symmetry_delta",
                "emg_change_ratio",
            },
        )
        self.assertIsInstance(report["downstream_teas_hint"]["emg_tension_alert"], bool)
        self.assertEqual(self.e.elapsed, self.e.total)
        with np.load(path / "eeg.npz") as raw:
            self.assertEqual(raw["uv"].shape, (25 * self.e.total, 8))
            self.assertEqual(raw["pulses"].sum(), 2 * 25)
            self.assertFalse(raw["pulses"][-500:].any())
        self.assertEqual(
            sum(
                k == Message.SET_OUTPUT for k, _, _ in self.e.interlock.driver.requests
            ),
            2,
        )
        checkpoint = handoff(
            "P001",
            self.e.session_id,
            self.e.arm,
            self.e.gesture,
            self.e.side,
            self.e.pre,
            self.e.post,
            self.e.trials,
        )
        self.assertEqual(asdict(checkpoint), report)
        self.assertTrue(TeasDeqiContract().prepare(checkpoint)["requires_review"])
        with self.assertRaises(ValueError):
            TeasDeqiContract().prepare(replace(checkpoint, protocol_arm=ProtocolArm.A))
        code, result = self.service.dispatch(
            "GET", "/api/report?patient_id=P001&session_id=" + self.e.session_id
        )
        self.assertEqual((code, result), (200, report))
        self.assertEqual(
            self.service.dispatch("GET", "/api/history?patient_id=P002"), (200, [])
        )

    def test_pause_resume_stop_latch(self):
        self.post("session/start", self.plan)
        self.run_until(Phase.FEEDBACK)
        self.assertTrue(self.e.snapshot()["safety"]["active"])
        self.post("session/pause")
        elapsed = self.e.elapsed
        self.service.tick()
        self.assertEqual(self.e.elapsed, elapsed)
        self.post("session/resume")
        self.assertFalse(self.e.snapshot()["safety"]["active"])
        self.post("estop")
        self.assertEqual(self.e.phase, Phase.ABORTED)
        self.assertFalse((self.e.directory / "eeg1_handoff.json").exists())
        self.post("session/start", self.plan, 400)
        self.post("clear-estop", {"operator_id": "  "}, 400)
        self.post("clear-estop", {"operator_id": "tester"})
        self.post("session/start", self.plan)
        self.post("session/stop")
        self.assertEqual(self.e.phase, Phase.ABORTED)

    def test_dropout_at_feedback_boundary(self):
        self.post("session/start", self.plan)
        self.run_until(Phase.IMAGERY)
        for _ in range(19):
            self.service.tick()
        self.assertTrue(self.e.mi.ready)
        self.e.amp.impedance[0] = 40
        self.service.tick()
        self.assertFalse(self.e.trials[0]["hit"])
        self.assertFalse(self.e.interlock.status().active)

    def test_refractory(self):
        self.e.cfg = replace(self.e.cfg, refractory_seconds=10)
        self.post("session/start", self.plan)
        self.run_until(Phase.COMPLETE)
        self.assertEqual([t["hit"] for t in self.e.trials], [True, False])

    def test_absent_erd_and_bad_rest(self):
        self.post("session/start", self.plan)
        self.e.amp.strength = 0
        self.run_until(Phase.COMPLETE)
        self.assertFalse(any(t["hit"] for t in self.e.trials))
        self.post("session/start", self.plan)
        self.e.amp.impedance[3] = 23
        self.run_until(Phase.ABORTED)
        self.assertFalse(self.e.interlock.status().authorized)

    def test_archive_and_model(self):
        p = self.post("patients", dict(name="test", affected_side="left", notes="ok"))
        self.post("patients", dict(patient_id=p["patient_id"], archived=True))
        self.post("session/start", self.plan | dict(patient_id=p["patient_id"]), 400)
        self.post("calibration/run", self.key)
        self.assertTrue(self.post("calibration/save", self.key)["saved"])
        self.assertIsNone(self.post("calibration/reset", self.key)["stats"])
        self.assertGreater(self.post("calibration/load", self.key)["stats"]["cv"], 0.75)
        self.assertIsNone(
            self.post("calibration/status", self.key | {"gesture_id": "hand_open"})[
                "stats"
            ]
        )
        self.post("session/start", self.plan)
        self.assertEqual(self.e.plan["decoder"], "CSP + LDA")
        self.run_until(Phase.COMPLETE)
        self.assertTrue(all(t["hit"] for t in self.e.trials))

    def test_rest_validation(self):
        for override in [
            dict(trials=0),
            dict(gesture_id="../x"),
            dict(patient_id="../p"),
            dict(protocol_arm="arm_b"),
            dict(pre_seconds=181),
            dict(fes={"channel": 2}),
            dict(fes={"current_ma": 10}),
        ]:
            self.post("session/start", self.plan | override, 400)
            self.assertFalse(self.e.running)
        self.assertIsNone(static_file("/%2e%2e/index.html", self.service.store.root))
        self.assertEqual(self.service.dispatch("GET", "/api/missing")[0], 404)

    def test_http_and_sse_in_memory(self):
        class Request:
            def __init__(self, raw):
                self.raw = raw
                self.out = b""

            def makefile(self, *args):
                return io.BytesIO(self.raw)

            def sendall(self, data):
                self.out += data
                if b"data: " in data:
                    raise BrokenPipeError

        class TestHandler(handler(self.service)):
            def log_message(self, *args):
                pass

        def request(data):
            conn = Request(data)
            TestHandler(conn, ("test", 0), None)
            return conn.out.split(b"\r\n\r\n", 1)

        head, body = request(b"GET /api/bootstrap HTTP/1.0\r\n\r\n")
        self.assertIn(b"200 OK", head)
        self.assertEqual(len(json.loads(body)["gestures"]), 5)
        data = json.dumps(self.plan).encode()
        head, body = request(
            b"POST /api/session/start HTTP/1.0\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n"
            % len(data)
            + data
        )
        self.assertTrue(json.loads(body)["running"])
        self.service.tick()
        head, body = request(b"GET /api/stream HTTP/1.0\r\n\r\n")
        self.assertIn(b"text/event-stream", head)
        state = json.loads(body[6:])
        self.assertEqual(body, sse(state))
        self.assertGreater(state.pop("snapshot_seq"), 0)
        self.assertEqual(state, self.e.snapshot())
        self.assertEqual(state["elapsed"], 1)

    def test_default_arm_a_left_hand(self):
        self.post("session/start", dict(patient_id="P002", gesture_id="tripod_grasp"))
        self.run_until(Phase.COMPLETE)
        report = load_handoff(self.e.directory / "eeg1_handoff.json")
        self.assertEqual(report.affected_side, "left")
        self.assertEqual(report.protocol_arm, ProtocolArm.A)
        self.assertEqual(report.eeg0_summary.samples, 1000)
        self.assertEqual(report.mi_fes_metrics["trials_triggered"], 3)
        self.assertEqual([t["latency_ms"] for t in self.e.trials], [2000] * 3)
        self.assertEqual(self.e.elapsed, 248)

    def test_reload_contract_and_reject_wrong_version(self):
        self.post("session/start", self.plan)
        self.run_until(Phase.COMPLETE)
        path = self.e.directory / "eeg1_handoff.json"
        self.assertEqual(
            TeasDeqiContract().prepare(load_handoff(path))["patient_id"], "P001"
        )
        path.write_text('{"schema_version":"unrecognized"}')
        with self.assertRaises(ValueError):
            load_handoff(path)

    def test_late_pause_invalidates_dwell(self):
        self.post("session/start", self.plan)
        self.run_until(Phase.IMAGERY)
        for _ in range(19):
            self.service.tick()
        self.assertTrue(self.e.mi.ready)
        self.post("session/pause")
        self.post("session/resume")
        self.service.tick()
        self.assertFalse(self.e.trials[0]["hit"])

    def test_contract_rejects_invalid_metrics_and_detaches_review(self):
        self.post("session/start", self.plan)
        self.run_until(Phase.COMPLETE)
        path = self.e.directory / "eeg1_handoff.json"
        report = load_handoff(path)
        review = TeasDeqiContract().prepare(report)
        review["baseline"]["mu"]["C3"] = -1
        review["hint"]["note"] = ""
        self.assertGreater(report.eeg1_summary.bandpowers["mu"]["C3"], 0)
        self.assertTrue(report.downstream_teas_hint["note"])
        for section, key, value in (
            ("mi_fes_metrics", "trials_triggered", 3),
            ("mi_fes_metrics", "trigger_rate", 0),
            ("mi_fes_metrics", "mean_confidence", True),
            ("delta_eeg1_minus_eeg0", "emg_change_ratio", float("nan")),
            ("downstream_teas_hint", "emg_tension_alert", "false"),
            ("downstream_teas_hint", "suggested_next_strategy", "unknown"),
        ):
            data = asdict(report)
            data[section][key] = value
            path.write_text(json.dumps(data))
            with self.subTest(key=key), self.assertRaises(ValueError):
                load_handoff(path)

    def test_abort_on_failed_stop_records_interrupted_feedback(self):
        self.post("session/start", self.plan)
        self.run_until(Phase.FEEDBACK)
        with patch.object(
            self.e.interlock.driver, "exchange", side_effect=TimeoutError
        ):
            with self.assertRaises(TimeoutError):
                self.e.abort()
        self.assertTrue(self.e.interlock.latched)
        self.assertFalse(self.e.running)
        session = json.loads((self.e.directory / "session.json").read_text())
        self.assertEqual(session["status"], "aborted")
        self.assertTrue(session["results"][-1]["interrupted"])

    def test_failed_control_ack_ends_session_and_allows_review(self):
        for command in ("start", "pause", "resume"):
            if command != "start":
                self.post("session/start", self.plan)
            if command == "resume":
                self.post("session/pause")
            body = self.plan if command == "start" else {}
            with (
                self.subTest(command=command),
                patch.object(self.e.interlock.driver, "exchange", return_value=b""),
            ):
                self.post("session/" + command, body, 400)
                self.assertEqual(self.e.phase, Phase.ABORTED)
                self.assertFalse(self.e.paused)
                self.assertTrue(self.e.interlock.latched)
                self.assertFalse((self.e.directory / "eeg1_handoff.json").exists())
            self.post("clear-estop", {"operator_id": "tester"})

    def test_feedback_rejects_spike_outside_pulse_blanking(self):
        self.post("session/start", self.plan)
        self.run_until(Phase.FEEDBACK)
        recv = self.e.amp.recv

        def spike(*args):
            p = recv(*args)
            p.data[5, 0] = 200
            return p

        with patch.object(self.e.amp, "recv", spike):
            self.service.tick()
        self.assertEqual(self.e.phase, Phase.ABORTED)
        self.assertFalse(self.e.interlock.status().active)
        self.assertTrue(self.e.trials[0]["interrupted"])

    def test_failed_session_save_withdraws_handoff(self):
        self.post("session/start", self.plan)
        self.run_until(Phase.POST)

        def fail_session(path, data):
            if path.name == "session.json":
                raise OSError("disk full")
            save_json(path, data)

        with patch("eeg_bridge.session_engine.save_json", fail_session):
            with self.assertRaises(OSError):
                for _ in range(self.e.duration):
                    self.e.tick()
        self.assertFalse((self.e.directory / "eeg1_handoff.json").exists())
        self.assertFalse(self.e.interlock.status().authorized)
        self.assertNotIn("训练完成", [m.label for m in self.e.events])

    def test_lost_lead_during_feedback_stops_and_blocks_report(self):
        self.post("session/start", self.plan)
        self.run_until(Phase.FEEDBACK)
        self.e.amp.impedance[3] = np.nan
        self.service.tick()
        self.assertEqual(self.e.phase, Phase.ABORTED)
        self.assertFalse(self.e.interlock.status().active)
        self.assertIsNone(json.loads(sse(self.e.snapshot())[6:])["eeg"]["impedance"][3])
        self.assertFalse((self.e.directory / "eeg1_handoff.json").exists())
