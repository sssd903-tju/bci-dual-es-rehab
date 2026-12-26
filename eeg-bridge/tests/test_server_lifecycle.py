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
from eeg_bridge.stimulator import Message


class TestDesktopBridge(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.service = server.Service(self.root)
        self.addCleanup(self.service.close)

    def test_close_stops_output_and_flushes_partial_session(self):
        plan = dict(patient_id="P001", gesture_id="hand_open")
        code, _ = self.service.dispatch("POST", "/api/session/start", plan)
        self.assertEqual(code, 200)
        engine = self.service.engine
        for _ in range(engine.total):
            self.service.tick()
            if engine.interlock.status().active:
                break
        self.assertTrue(engine.interlock.status().active)
        self.service.close()
        self.service.close()
        self.assertEqual(engine.interlock.driver.requests[-1][0], Message.STOP_OUTPUT)
        self.assertTrue(engine.interlock.closed.is_set())
        self.assertFalse(engine.interlock.status().active)
        self.assertEqual(
            self.service.dispatch("POST", "/api/session/start", plan)[0], 503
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

    def request(self, method, path, origin):
        connection = Mock()
        connection.makefile.return_value = io.BytesIO(
            f"{method} {path} HTTP/1.0\r\nOrigin: {origin}\r\n"
            "Content-Type: application/json\r\n\r\n".encode()
        )
        response = io.BytesIO()

        def send(data):
            response.write(data)
            if data.startswith(b"data: "):
                raise BrokenPipeError

        connection.sendall.side_effect = send
        handler = server.handler(self.service, serve_static=False)
        with patch.object(handler, "log_message"):
            handler(connection, ("test", 0), None)
        return response.getvalue().split(b"\r\n\r\n", 1)[0]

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
