import io
import json
import os
from pathlib import Path
import signal
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np

from eeg_bridge import server
from eeg_bridge.patient_store import PatientStore
from eeg_bridge.stimulator import Message


class TestDesktopBridge(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.service = server.Service(self.root)
        self.addCleanup(self.service.close)
        self.plan = dict(patient_id="P001", gesture_id="hand_open")

    def test_failed_acquisition_and_failed_save_require_clear_and_new_source(self):
        engine = self.service.engine
        dispatch = self.service.dispatch
        self.assertEqual(dispatch("POST", "/api/session/start", self.plan)[0], 200)
        with (
            patch.object(engine.amp, "recv", side_effect=RuntimeError("fault")) as read,
            patch.object(engine, "_save", side_effect=OSError("disk full")),
            self.assertLogs("eeg_bridge.server", "ERROR"),
        ):
            self.service.tick()
            self.assertFalse(engine.running)
            self.assertTrue(engine.interlock.latched)
            self.assertFalse(engine.interlock.status().authorized)
            self.assertEqual(dispatch("POST", "/api/session/start", self.plan)[0], 400)
            code, _ = dispatch("POST", "/api/clear-estop", {"operator_id": "test"})
            self.assertEqual(code, 200)
            self.service.tick()
            read.assert_called_once()
        self.assertEqual(dispatch("POST", "/api/session/start", self.plan)[0], 200)
        self.service.tick()
        self.assertEqual(engine.elapsed, 1)

    def start_feedback(self):
        engine = self.service.engine
        code, _ = self.service.dispatch("POST", "/api/session/start", self.plan)
        self.assertEqual(code, 200)
        for _ in range(engine.total):
            self.service.tick()
            if engine.interlock.status().active:
                return engine
        self.fail("expected active feedback")

    def test_clear_estop_cannot_interrupt_active_output(self):
        engine = self.start_feedback()
        code, _ = self.service.dispatch(
            "POST", "/api/clear-estop", {"operator_id": "test"}
        )
        self.assertEqual(code, 400)
        self.assertTrue(engine.interlock.status().active)

    def test_recordings_are_isolated_by_patient_and_session(self):
        engine = self.service.engine
        dispatch = self.service.dispatch
        dispatch("POST", "/api/session/start", self.plan | {"trials": 1})
        for _ in range(engine.total):
            self.service.tick()
        valid = "/api/report?patient_id=P001&session_id=" + engine.session_id
        self.assertEqual(dispatch("GET", valid)[0], 200)
        path = engine.directory / "eeg1_handoff.json"
        report = json.loads(path.read_text())
        path.write_text(json.dumps(report | {"patient_id": "P002"}))
        self.assertEqual(dispatch("GET", valid)[0], 400)
        damaged = engine.directory.parent / "broken"
        damaged.mkdir()
        (damaged / "session.json").write_text("{")
        with self.assertLogs("eeg_bridge.server", "WARNING"):
            code, rows = dispatch("GET", "/api/history?patient_id=P001")
        self.assertEqual(code, 200)
        self.assertEqual([row["session_id"] for row in rows], [engine.session_id])
        self.assertFalse(rows[0]["ready"])
        self.assertNotIn("events", rows[0])

    def test_invalid_patient_identifiers_cannot_create_or_redirect_archives(self):
        for invalid in (None, False, [], "../file"):
            code, _ = self.service.dispatch(
                "POST", "/api/patients", {"patient_id": invalid, "name": "test"}
            )
            self.assertEqual(code, 400)
        self.assertEqual(len(self.service.store.records), 2)
        records = json.loads(self.service.store.path.read_text())
        for invalid in ("../file", "P002"):
            records[0]["patient_id"] = invalid
            self.service.store.path.write_text(json.dumps(records))
            with self.assertRaises(ValueError):
                PatientStore(self.root)

    def test_partial_or_corrupt_calibration_is_not_enabled(self):
        def calibration(action):
            return self.service.dispatch(
                "POST", "/api/calibration/" + action, self.plan
            )

        self.assertEqual(calibration("run")[0], 200)
        self.assertTrue(calibration("save")[1]["saved"])
        calibration("reset")
        stats_file = self.root / "P001/models/right-hand_open.json"
        stats_file.write_text('{"cv": NaN, "epochs": 24, "erd_db": 0}')
        self.assertEqual(calibration("load")[0], 400)
        self.assertIsNone(calibration("status")[1]["stats"])
        stats_file.unlink()
        self.assertFalse(calibration("status")[1]["saved"])

    def test_close_stops_output_and_flushes_partial_session(self):
        engine = self.start_feedback()
        self.service.close()
        self.service.close()
        self.assertEqual(engine.interlock.driver.requests[-1][0], Message.STOP_OUTPUT)
        self.assertTrue(engine.interlock.closed.is_set())
        self.assertFalse(engine.interlock.status().active)
        self.assertEqual(
            self.service.dispatch("POST", "/api/session/start", self.plan)[0], 503
        )
        record = json.loads((engine.directory / "session.json").read_text())
        self.assertEqual(record["status"], "aborted")
        self.assertFalse((engine.directory / "eeg1_handoff.json").exists())
        with np.load(engine.directory / "eeg.npz") as raw:
            self.assertEqual(raw["uv"].shape, (engine.elapsed * 25, 8))

    def test_cli_reports_bound_port_and_closes_on_signal(self):
        for sig in (signal.SIGTERM, signal.SIGINT):
            with (
                self.subTest(sig=sig),
                patch.dict(os.environ, EEG_BRIDGE_PARENT_PIPE="0"),
                patch.object(server, "ThreadingHTTPServer") as http,
                patch.object(server, "Service") as service,
                patch("builtins.print") as output,
            ):
                listener = http.return_value.__enter__.return_value
                listener.server_address = ("127.0.0.1", 49876)
                listener.handle_request.side_effect = lambda: signal.getsignal(sig)(
                    sig, None
                )
                server.main(
                    ["--port", "0", "--no-static", "--recordings", str(self.root)]
                )
                service.assert_called_once_with(self.root)
                self.assertEqual(http.call_args.args[0], ("127.0.0.1", 0))
                output.assert_called_once_with(
                    "EEG_BRIDGE_READY",
                    f'{{"host":"127.0.0.1","port":49876,"pid":{os.getpid()}}}',
                    flush=True,
                )
                service.return_value.close.assert_called_once()

    def response(
        self,
        method,
        path,
        origin,
        body=b"",
        length=None,
        host="127.0.0.1:41329",
        serve_static=False,
    ):
        connection = Mock()
        size = len(body) if length is None else length
        connection.makefile.return_value = io.BytesIO(
            f"{method} {path} HTTP/1.0\r\nOrigin: {origin}\r\n"
            f"Host: {host}\r\nContent-Length: {size}\r\n"
            "Content-Type: application/json\r\n\r\n".encode()
            + body
        )
        response = io.BytesIO()

        def send(data):
            response.write(data)
            if data.startswith(b"data: "):
                raise BrokenPipeError

        connection.sendall.side_effect = send
        handler = server.handler(self.service, serve_static=serve_static)
        with patch.object(handler, "log_message"):
            handler(connection, ("test", 0), Mock(server_port=41329))
        return response.getvalue().split(b"\r\n\r\n", 1)

    def request(self, method, path, origin):
        return self.response(method, path, origin)[0]

    def test_ephemeral_static_origin_receives_ordered_state_across_rest_and_sse(self):
        origin = "http://127.0.0.1:41329"
        bootstrap = self.response("GET", "/api/bootstrap", origin, serve_static=True)
        command = self.response("POST", "/api/estop", origin, b"{}", serve_static=True)
        stream = self.response("GET", "/api/stream", origin, serve_static=True)
        for head, _ in (bootstrap, command, stream):
            self.assertIn(b"200 OK", head)
        seq = json.loads(bootstrap[1])["state"]["snapshot_seq"]
        command_seq = json.loads(command[1])["snapshot_seq"]
        state = json.loads(stream[1].removeprefix(b"data: "))
        self.assertLess(seq, command_seq)
        self.assertLess(command_seq, state["snapshot_seq"])
        self.assertTrue(state["safety"]["latched"])
        self.service.close()
        head, data = self.response("GET", "/api/stream", origin, serve_static=True)
        self.assertIn(b"503 Service Unavailable", head)
        self.assertNotIn(b"data: ", data)

    def test_bad_origins_and_malformed_json_do_not_mutate_state(self):
        origin = "tauri://localhost"
        endpoint = "/api/estop"
        self.assertIn(
            b"403 Forbidden", self.request("POST", endpoint, "https://example.invalid")
        )
        self.assertIn(
            b"403 Forbidden",
            self.response("POST", endpoint, origin, host="example.invalid")[0],
        )
        for body, size in (
            (b"{}", 3),
            (b"{}", 65537),
            (b'{"n":NaN}', None),
            (b'{"n":1e999}', None),
            (b'{"x":"\\ud800"}', None),
            (b"[" * 2000 + b"]" * 2000, None),
        ):
            head, _ = self.response("POST", endpoint, origin, body, size)
            self.assertIn(b"400 Bad Request", head)
        self.assertFalse(self.service.engine.interlock.latched)
        self.assertIsNone(server.static_file("/%00", self.root))

    def test_desktop_preflight_and_stream(self):
        for origin in (
            "tauri://localhost",
            "http://tauri.localhost",
            "http://127.0.0.1:5173",
        ):
            allow = f"Access-Control-Allow-Origin: {origin}".encode()
            preflight = self.request("OPTIONS", "/api/estop", origin)
            self.assertIn(b"204 No Content", preflight)
            self.assertIn(b"Access-Control-Allow-Headers: Content-Type", preflight)
            self.assertIn(allow, preflight)
            self.assertIn(allow, self.request("GET", "/api/stream", origin))
            self.assertIn(allow, self.request("POST", "/api/estop", origin))
        blocked = self.request("OPTIONS", "/api/estop", "https://example.invalid")
        self.assertIn(b"403 Forbidden", blocked)
        self.assertNotIn(b"Access-Control-Allow-Origin", blocked)
        with patch.object(server, "static_file") as static_file:
            self.assertIn(
                b"404 Not Found", self.request("GET", "/", "tauri://localhost")
            )
            static_file.assert_not_called()
