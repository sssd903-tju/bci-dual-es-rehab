"""Socket-free tests for source, sidecar and desktop runtime contracts."""

from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import signal
import struct
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest import TestCase
from unittest.mock import Mock, patch

from bci_tcm_rehab import runtime
from bci_tcm_rehab.bridge import server
from bci_tcm_rehab.stimulator.protocol import MessageType, decode_frame


ROOT = Path(__file__).resolve().parents[1]


class RuntimeTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "BCI_TCM_SUPERVISED": "",
                    "BCI_TCM_DATA_DIR": "",
                    "LOCALAPPDATA": "",
                    "XDG_DATA_HOME": "",
                },
            )
        )
        logger = logging.getLogger()
        initial = logger.handlers[:]

        def restore_logging():
            for handler in logger.handlers[:]:
                if handler not in initial:
                    logger.removeHandler(handler)
                    handler.close()

        self.addCleanup(logger.setLevel, logger.level)
        self.addCleanup(restore_logging)

    def test_data_dir_priority(self):
        os.environ["BCI_TCM_DATA_DIR"] = str(self.root)
        self.assertEqual(runtime.resolve_app_data_dir(), self.root)
        override = self.root / "explicit"
        self.assertEqual(runtime.resolve_app_data_dir(override), override)

    def test_platforms(self):
        platforms = {
            "darwin": "Library/Application Support",
            "win32": "AppData/Local",
            "linux": ".local/share",
        }
        with patch.object(Path, "home", return_value=self.root):
            for platform, folder in platforms.items():
                with self.subTest(platform=platform), patch.object(sys, "platform", platform):
                    self.assertEqual(
                        runtime.resolve_app_data_dir(), self.root / folder / "bci-tcm-rehab"
                    )
            for platform, key in [("linux", "XDG_DATA_HOME"), ("win32", "LOCALAPPDATA")]:
                os.environ[key] = str(self.root / "custom")
                with patch.object(sys, "platform", platform):
                    self.assertEqual(
                        runtime.resolve_app_data_dir(), self.root / "custom/bci-tcm-rehab"
                    )

    def test_resource_paths(self):
        resource = "configs/default_system.json"
        self.assertFalse(runtime.is_frozen())
        self.assertEqual(runtime.resolve_resource_path(resource), ROOT / resource)
        with (
            patch.object(sys, "frozen", True, create=True),
            patch.object(sys, "_MEIPASS", str(self.root), create=True),
        ):
            self.assertTrue(runtime.is_frozen())
            self.assertEqual(runtime.resolve_resource_path(resource), self.root / resource)

    def test_runtime_dirs_and_logging(self):
        dirs = runtime.ensure_runtime_dirs(self.root / "data")
        self.assertEqual(set(dirs), {"data_dir", "logs", "recordings", "configs"})
        self.assertTrue(all(p.is_dir() for p in dirs.values()))
        self.assertEqual(runtime.ensure_runtime_dirs(dirs["data_dir"]), dirs)
        for _ in range(2):
            path = runtime.configure_logging(dirs["logs"])
        handlers = logging.getLogger().handlers
        files = [h for h in handlers if h.name == "bridge.file"]
        self.assertEqual(len(files), 1)
        self.assertIsInstance(files[0], RotatingFileHandler)
        self.assertEqual((files[0].maxBytes, files[0].backupCount), (2 * 1024**2, 3))
        self.assertEqual([h.stream for h in handlers if h.name == "bridge.stderr"], [sys.stderr])
        self.assertEqual(path, dirs["logs"] / "bridge.log")
        logging.info("日志测试")
        self.assertIn("日志测试", path.read_text(encoding="utf-8"))

    def run_bridge(self, *args, signum=signal.SIGTERM, on_request=None):
        output = StringIO()
        previous = signal.getsignal(signum)
        with (
            patch.object(sys, "argv", ["bridge", "--port", "0", *map(str, args)]),
            patch.object(server, "ThreadingHTTPServer") as http,
            redirect_stdout(output),
        ):
            instance = http.return_value.__enter__.return_value
            instance.server_address = ("127.0.0.1", 41021)

            def request():
                if on_request:
                    on_request(instance.service)
                signal.getsignal(signum)(signum, None)

            instance.handle_request.side_effect = request
            server.main()
            http.assert_called_once_with(("127.0.0.1", 0), server.BridgeHandler)
            instance.handle_request.assert_called_once()
        self.assertEqual(signal.getsignal(signum), previous)
        self.assertTrue(instance.service._closed)
        return instance, output.getvalue()

    def test_readiness_port_file_and_system_info(self):
        data = self.root / "模拟"
        port_file = self.root / "port.json"
        port_file.write_text("old")
        instance, line = self.run_bridge(
            "--data-dir", data, "--port-file", port_file, "--no-static"
        )
        expected = dict(host="127.0.0.1", port=41021, pid=os.getpid(), data_dir=str(data))
        self.assertEqual(
            line, "BCI_TCM_BRIDGE_READY " + json.dumps(expected, separators=(",", ":")) + "\n"
        )
        self.assertEqual(json.loads(port_file.read_text()), expected)
        self.assertIsNone(instance.static_dir)
        conn = Mock()
        conn.makefile.return_value = BytesIO(b"GET /api/system/info HTTP/1.0\r\n\r\n")
        response = BytesIO()
        conn.sendall.side_effect = response.write
        server.BridgeHandler(conn, ("memory", 0), instance)
        headers, payload = response.getvalue().split(b"\r\n\r\n")
        self.assertIn(b"200 OK", headers)
        self.assertEqual(
            json.loads(payload),
            dict(
                **expected,
                frozen=False,
                platform=sys.platform,
                version="0.2.0",
                recordings_dir=str(data / "recordings"),
                log_file=str(data / "logs/bridge.log"),
            ),
        )

    def test_source_defaults_and_override(self):
        with patch.object(server, "BridgeService") as service:
            instance, _ = self.run_bridge()
            self.assertEqual(service.call_args.args[0], Path("recordings"))
            self.assertIsNone(instance.system_info["log_file"])
        other = self.root / "custom"
        instance, _ = self.run_bridge("--recordings", other, "--data-dir", self.root)
        self.assertEqual(instance.service.root, other)

    def test_parent_pipe_eof_stops_supervised_bridge(self):
        instance = Mock()
        # Close the parent's end before startup to simulate an early shell exit.
        read_fd, write_fd = os.pipe()
        os.close(write_fd)
        with (
            os.fdopen(read_fd, "rb") as pipe,
            patch.object(sys, "stdin", pipe),
            patch.dict(os.environ, BCI_TCM_SUPERVISED="1"),
            redirect_stdout(StringIO()),
        ):
            # Bound the test if the EOF handler fails to stop the request loop.
            deadline = monotonic() + 2

            def poll():
                self.assertLess(monotonic(), deadline)
                sleep(0.01)

            instance.handle_request.side_effect = poll
            server.serve(instance, {}, None)
        instance.service.close.assert_called_once_with()

    def test_frozen_defaults_and_sigint_close_active_session(self):
        os.environ["BCI_TCM_DATA_DIR"] = str(self.root)

        def start(service):
            service.start("p_001", "mi_fes")
            service.pause()

        with (
            patch.object(sys, "frozen", True, create=True),
            patch.object(sys, "_MEIPASS", str(ROOT), create=True),
        ):
            instance, _ = self.run_bridge(signum=signal.SIGINT, on_request=start)
        self.assertTrue(instance.system_info["frozen"])
        service = instance.service
        self.assertEqual(service.root, self.root / "recordings")
        self.assertEqual(service.sessions()[0]["state"], "estop")
        self.assertTrue((service._live.core.log.directory / "eeg_snapshot.npz").is_file())
        self.assertEqual(
            decode_frame(service._live.core.transport.frames[-1]).msg_type, MessageType.STOP_OUTPUT
        )

    def test_icons(self):
        icons = ROOT / "clinical-console/src-tauri/icons"
        png = b"\x89PNG\r\n\x1a\n"
        for name, size in [("32x32", 32), ("128x128", 128), ("128x128@2x", 256), ("icon", 512)]:
            raw = (icons / f"{name}.png").read_bytes()
            self.assertEqual(raw[:8], png)
            self.assertEqual(struct.unpack(">IIBB", raw[16:26]), (size, size, 8, 6))
        ico = (icons / "icon.ico").read_bytes()
        self.assertEqual(ico[:4], b"\x00\x00\x01\x00")
        offset = int.from_bytes(ico[18:22], "little")
        self.assertEqual(ico[offset : offset + 8], png)
        icns = (icons / "icon.icns").read_bytes()
        self.assertEqual(icns[:4], b"icns")
        self.assertEqual(int.from_bytes(icns[4:8], "big"), len(icns))
        self.assertEqual(icns[16:24], png)
