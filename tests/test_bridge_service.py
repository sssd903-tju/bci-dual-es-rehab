"""Socket-free bridge coverage, including actual HTTP framing and SSE delivery."""

from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

import numpy as np

from bci_tcm_rehab.bridge import BridgeService, PatientStore
from bci_tcm_rehab.bridge.server import BridgeHandler
from bci_tcm_rehab.session.orchestrator import RehabOrchestrator
from bci_tcm_rehab.stimulator.protocol import MessageType, decode_frame
from bci_tcm_rehab.types import SystemMode


class BridgeTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bridge = BridgeService(self.root)
        self.addCleanup(self.bridge.close)
        self.patients = self.bridge.patients

    def test_archive_validation_persistence_and_concurrency(self):
        self.assertEqual(self.patients.list()[0]["id"], "p_001")
        data = dict(
            name="张三",
            affected_side="left",
            fma_ue=66,
            mas="1+",
            notes="试验",
            acupoint_preset=["内关 PC6"],
            tcm_syndrome="风痰阻络证",
        )
        with ThreadPoolExecutor(4) as pool:
            records = list(pool.map(self.patients.create, [data] * 10))
        pid = records[0]["id"]
        data["acupoint_preset"].clear()
        for invalid in (
            dict(id="../"),
            dict(name="  "),
            dict(fma_ue=-1),
            dict(fma_ue=67),
            dict(fma_ue=float("nan")),
            dict(mas="5"),
            dict(affected_side="up"),
            dict(acupoint_preset="PC6"),
            dict(archived=1),
        ):
            with self.assertRaises(ValueError):
                self.patients.update(pid, invalid)
        self.patients.update(pid, dict(archived=True, notes="已归档"))
        store = PatientStore(self.root / "patients.json")
        self.assertEqual(len(store.list()), 11)
        self.assertEqual(store.get(pid)["acupoint_preset"], ["内关 PC6"])
        self.assertTrue(store.get(pid)["archived"])
        with self.assertRaises(ValueError):
            self.bridge.start(pid, "mi_fes")
        with self.assertRaises(KeyError):
            self.bridge.sessions("../")

    def test_dual_mode_matches_phase_one_audit_and_eeg(self):
        second = self.patients.create(dict(name="测试", affected_side="right"))
        for mode, duration, pid in (("mi_fes", 12, "p_001"), ("teas_deqi", 18, second["id"])):
            start = self.bridge.start(pid, mode, duration, False, seed=17)
            self.assertTrue(self.bridge.wait(5))
            state = self.bridge.state()
            json.dumps(state, allow_nan=False)
            self.assertEqual(state["engine"]["state"], "completed")
            dest = self.root / pid / start["engine"]["session_id"]
            meta = json.loads((dest / "session_meta.json").read_text())
            self.assertEqual(meta["patient"], self.patients.get(pid))
            ref = RehabOrchestrator(SystemMode(mode), seed=17).run(duration, self.root / "ref")
            self.assertEqual(
                (dest / "events.jsonl").read_bytes(),
                (Path(ref.directory) / "events.jsonl").read_bytes(),
            )
            with (
                np.load(dest / "eeg_snapshot.npz") as saved,
                np.load(Path(ref.directory) / "eeg_snapshot.npz") as expected,
            ):
                np.testing.assert_array_equal(saved["data"], expected["data"])
                frame = state["eeg_frame"]
                self.assertEqual(np.shape(frame["samples_uv"]), (8, 125))
                np.testing.assert_array_equal(frame["timestamps"], saved["timestamps"][-500::4])
                self.assertEqual(state["engine"]["blanked_samples"], saved["artifact"].sum())
            self.assertEqual(len(self.bridge.sessions(pid)), 1)
        teas, mi = self.bridge.sessions()
        self.assertEqual(mi["mi_hits"], 2)
        self.assertGreater(teas["peak_deqi"], teas["mean_deqi"])
        self.assertEqual(teas["assessments"], 4)

    def test_pause_resume_stop_and_pacing(self):
        b = self.bridge
        b.start("p_001", "mi_fes", target_side="left")
        stream = b.stream(timeout=1)
        next(stream)
        self.assertEqual(next(stream)["engine"]["sample_index"], 50)
        paused = b.pause()
        paused_frames = b.stream(0.23)
        self.assertEqual(next(paused_frames), paused)
        self.assertIsNone(next(paused_frames))
        self.assertEqual(b.state(), paused)
        self.assertTrue(paused["engine"]["paused"])
        self.assertEqual(paused["mi_fes"]["target_side"], "left")
        with self.assertRaises(RuntimeError):
            b.start("p_001", "teas_deqi")
        b.resume()
        resumed_frames = b.stream(2)
        next(resumed_frames)
        self.assertIsNotNone(next(resumed_frames))
        self.assertGreater(b.stop()["engine"]["sample_index"], paused["engine"]["sample_index"])
        self.assertEqual(b.sessions()[0]["state"], "stopped")

    def test_pause_active_teas_does_not_replay_or_evaluate_partial_train(self):
        c = RehabOrchestrator(SystemMode.TEAS_DEQI)
        c.prepare(15, self.root)
        c.amplifier.start()
        try:
            while c.now < 8.2:
                c.step()
            self.assertTrue(c.safety.status.active)
            c.pause_output()
            self.assertFalse(c.safety.status.active)
            while c.now < 11:
                self.assertFalse(c.step().artifact.any())
            self.assertEqual(c.assessments, 1)
            c.step()
            self.assertLessEqual(c.last_command.current_ma, c.cfg.teas_limits.max_step_ma)
        finally:
            c.finish()

    def test_latched_stop_requires_clear_and_fresh_heartbeat(self):
        b = self.bridge
        b.start("p_001", "teas_deqi")
        b.pause()
        streams = [b.stream(0.01), b.stream(0.01)]
        for stream in streams:
            self.assertTrue(next(stream)["engine"]["paused"])
        b.estop("测试急停")
        for stream in streams:
            self.assertTrue(next(stream)["hardware"]["estop_latched"])
        self.assertTrue(b.wait(2))
        self.assertEqual(b.sessions()[0]["state"], "estop")
        frames = b._live.core.transport.frames
        self.assertEqual(decode_frame(frames[-2]).msg_type, MessageType.ESTOP)
        with self.assertRaises(RuntimeError):
            b.start("p_001", "mi_fes")
        with self.assertRaises(RuntimeError):
            b.clear_estop("  ")
        self.assertTrue(b.clear_estop("op-1")["hardware"]["watchdog_ok"])
        b.start("p_001", "mi_fes", 0.2, False)
        self.assertTrue(b.wait(2))
        self.assertEqual(b.sessions()[0]["state"], "completed")

    def test_fault_preserves_latch_and_metadata(self):
        with patch.object(RehabOrchestrator, "step", side_effect=OSError("lost EEG")):
            self.bridge.start("p_001", "mi_fes", pace_realtime=False)
            self.assertTrue(self.bridge.wait(2))
        self.assertEqual(self.bridge.state()["hardware"]["estop_reason"], "lost EEG")
        self.assertEqual(self.bridge.sessions()[0]["state"], "fault")

    def test_estop_during_active_train(self):
        b = self.bridge
        b.start("p_001", "mi_fes", 12)
        for frame in b.stream(2):
            self.assertIsNotNone(frame)
            self.assertTrue(frame["engine"]["running"])
            if frame["mi_fes"]["fes_active"]:
                break
        stopped = b.estop("active train")
        self.assertFalse(stopped["hardware"]["output_active"])
        self.assertTrue(stopped["hardware"]["estop_latched"])
        self.assertTrue(b.wait(2))
        kinds = [decode_frame(packet).msg_type for packet in b._live.core.transport.frames]
        self.assertEqual(
            kinds[-3:], [MessageType.SET_OUTPUT, MessageType.ESTOP, MessageType.STOP_OUTPUT]
        )
        self.assertEqual(b.sessions()[0]["trains"], 1)

    def test_resume_heartbeat_failure_ends_session(self):
        b = self.bridge
        b.start("p_001", "teas_deqi")
        b.pause()
        with patch.object(b._live.core.safety, "heartbeat", side_effect=OSError("lost ACK")):
            with self.assertRaises(OSError):
                b.resume()
        self.assertTrue(b.wait(2))
        self.assertTrue(b.state()["hardware"]["estop_latched"])
        self.assertEqual(b.sessions()[0]["state"], "fault")

    def http(self, method, path, body=None, status=200):
        data = b"" if body is None else json.dumps(body).encode()
        request = f"{method} {path} HTTP/1.0\r\nContent-Length: {len(data)}\r\n\r\n".encode() + data
        conn = Mock()
        conn.makefile.return_value = BytesIO(request)
        output = BytesIO()
        conn.sendall.side_effect = output.write
        server = SimpleNamespace(service=self.bridge, static_dir=self.root / "dist")
        with patch.object(BridgeHandler, "log_message"):
            BridgeHandler(conn, ("memory", 0), server)
        headers, payload = output.getvalue().split(b"\r\n\r\n", 1)
        self.assertIn(f" {status} ".encode(), headers)
        self.assertIn(b"Access-Control-Allow-Origin: *", headers)
        if b"application/json; charset=utf-8" in headers and payload:
            return json.loads(payload)
        return payload

    def test_rest_and_static_boundary(self):
        self.http("OPTIONS", "/api/state", status=204)
        self.assertEqual(self.http("GET", "/api/health")["version"], "0.2.0")
        self.assertEqual(self.http("GET", "/api/state"), self.bridge.state())
        patient = self.http("POST", "/api/patients", dict(name="李", affected_side="left"), 201)
        pid = patient["id"]
        self.http("PATCH", "/api/patients/" + pid, dict(mas="1+"))
        self.assertEqual(self.http("GET", "/api/patients")["patients"][-1]["mas"], "1+")
        start = dict(patient_id=pid, mode="teas_deqi", duration_s=1, pace_realtime=False)
        for key, value in (
            ("duration_s", -1),
            ("mode", "invalid"),
            ("seed", -1),
            ("pace_realtime", "false"),
            ("target_side", "unknown"),
            ("limits", {}),
        ):
            self.http("POST", "/api/session/start", {**start, key: value}, 400)
        self.http("POST", "/api/session/start", start)
        self.assertTrue(self.bridge.wait(2))
        self.assertEqual(len(self.http("GET", "/api/sessions?patient_id=" + pid)["sessions"]), 1)
        self.http("POST", "/api/safety/estop", dict(reason="manual"))
        self.http("POST", "/api/session/start", start, 409)
        self.http("POST", "/api/safety/clear_estop", dict(operator_id="op"))
        (self.root / "dist").mkdir()
        (self.root / "dist/index.html").write_text("app")
        self.assertEqual(self.http("GET", "/"), b"app")
        self.http("GET", "/%2e%2e/patients.json", status=404)

    def test_sse_framing_and_keepalive(self):
        stream = self.bridge.stream(0.001)
        frames = [next(stream), next(stream)]
        with patch.object(self.bridge, "stream", return_value=iter(frames)):
            raw = self.http("GET", "/api/stream")
        self.assertTrue(raw.startswith(b"event: telemetry\ndata: "))
        self.assertTrue(raw.endswith(b"\n\n: keepalive\n\n"))
        self.assertEqual(json.loads(raw.splitlines()[1][6:]), self.bridge.state())
