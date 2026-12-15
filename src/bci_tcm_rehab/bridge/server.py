"""Local REST/SSE adapter and optional production console."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import mimetypes
import os
from pathlib import Path
import signal
import sys
from tempfile import NamedTemporaryFile
from threading import Thread
from urllib.parse import parse_qs, unquote, urlsplit

from ..config import load_config
from ..runtime import (
    configure_logging,
    ensure_runtime_dirs,
    is_frozen,
    resolve_app_data_dir,
    resolve_resource_path,
)
from .service import BridgeService

logger = logging.getLogger(__name__)


def encode(data: object) -> bytes:
    return json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode(
        "utf-8"
    )


class BridgeHandler(BaseHTTPRequestHandler):
    def log_request(self, code="-", size="-") -> None:
        # Avoid persisting patient identifiers from request URLs.
        logger.debug("HTTP %s %s", self.command, code)

    def end_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PATCH, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _send(
        self, status: int, data: bytes, mime: str = "application/json; charset=utf-8"
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self) -> None:
        self._send(204, b"")

    def _stream(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        for frame in self.server.service.stream():
            self.wfile.write(
                b": keepalive\n\n"
                if frame is None
                else b"event: telemetry\ndata: " + encode(frame) + b"\n\n"
            )
            self.wfile.flush()

    def _static(self, path: str) -> None:
        root = self.server.static_dir
        if root:
            root = root.resolve()
            file = (root / (path.lstrip("/") or "index.html")).resolve()
            if file.is_relative_to(root) and file.is_file():
                mime = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
                self._send(200, file.read_bytes(), mime)
                return
        self._send(404, encode({"error": "资源不存在"}))

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 <= length <= 65536:
            raise ValueError("请求过长")
        data = json.loads(self.rfile.read(length)) if length else {}
        if not isinstance(data, dict):
            raise ValueError("请求应为 JSON 对象")
        return data

    def _api(self, path: str, query: str) -> tuple[int, object]:
        service = self.server.service
        if self.command == "GET":
            if path == "/api/health":
                return 200, dict(ok=True, service="bci_tcm_bridge", version="0.2.0")
            if path == "/api/system/info":
                return 200, self.server.system_info
            if path == "/api/state":
                return 200, service.state()
            if path == "/api/patients":
                return 200, dict(patients=service.patients.list())
            if path == "/api/sessions":
                pid = parse_qs(query).get("patient_id", [None])[0]
                return 200, dict(sessions=service.sessions(pid))
        elif self.command == "PATCH" and path.startswith("/api/patients/"):
            return 200, service.patients.update(path.removeprefix("/api/patients/"), self._body())
        elif self.command == "POST":
            body = self._body()
            if path == "/api/patients":
                return 201, service.patients.create(body)
            actions = {
                "/api/session/start": service.start,
                "/api/session/pause": service.pause,
                "/api/session/resume": service.resume,
                "/api/session/stop": service.stop,
                "/api/safety/estop": service.estop,
                "/api/safety/clear_estop": service.clear_estop,
            }
            if path in actions:
                return 200, actions[path](**body)
        return 404, {"error": "接口不存在"}

    def _dispatch(self) -> None:
        url = urlsplit(self.path)
        path = unquote(url.path)
        try:
            if self.command == "GET" and path == "/api/stream":
                self._stream()
                return
            if self.command == "GET" and not path.startswith("/api/"):
                self._static(path)
                return
            status, data = self._api(path, url.query)
            self._send(status, encode(data))
        except KeyError as exc:
            self._send(404, encode(dict(error=str(exc))))
        except (ValueError, TypeError, OverflowError) as exc:
            self._send(400, encode(dict(error=str(exc))))
        except RuntimeError as exc:
            self._send(409, encode(dict(error=str(exc))))
        except ConnectionError:
            return
        except OSError:
            self._send(500, encode(dict(error="无法读写本地文件")))

    do_GET = do_POST = do_PATCH = _dispatch


def announce_ready(payload: dict, port_file: Path | None) -> None:
    # ASCII escapes keep Windows redirected stdout independent of the code page.
    line = json.dumps(payload, separators=(",", ":"))
    if port_file:
        port_file.parent.mkdir(parents=True, exist_ok=True)
        out = NamedTemporaryFile(dir=port_file.parent, delete=False)
        temp = Path(out.name)
        try:
            with out:
                out.write(line.encode("utf-8"))
            temp.replace(port_file)
        finally:
            temp.unlink(missing_ok=True)
    print("BCI_TCM_BRIDGE_READY " + line, flush=True)


def serve(server: ThreadingHTTPServer, ready: dict, port_file: Path | None) -> None:
    stopping = False

    def stop(*_args):
        nonlocal stopping
        stopping = True

    def watch_parent():
        # The desktop shell owns the write end. EOF also covers a shell crash.
        try:
            os.read(sys.stdin.fileno(), 1)
        finally:
            stop()

    previous = {sig: signal.signal(sig, stop) for sig in (signal.SIGTERM, signal.SIGINT)}
    try:
        if os.getenv("BCI_TCM_SUPERVISED") == "1":
            Thread(target=watch_parent, daemon=True).start()
        server.timeout = 0.1
        announce_ready(ready, port_file)
        while not stopping:
            server.handle_request()
    finally:
        try:
            server.service.close()
            logger.info("Bridge closed")
        finally:
            for sig, handler in previous.items():
                signal.signal(sig, handler)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8780)
    parser.add_argument("--recordings", type=Path)
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--port-file", type=Path)
    parser.add_argument("--static-dir", type=Path, default=Path("clinical-console/dist"))
    parser.add_argument("--no-static", action="store_true")
    args = parser.parse_args()
    recordings = args.recordings
    log_file = None
    if args.data_dir or is_frozen() or os.getenv("BCI_TCM_DATA_DIR"):
        dirs = ensure_runtime_dirs(resolve_app_data_dir(args.data_dir))
        data_dir = dirs["data_dir"]
        recordings = recordings or dirs["recordings"]
        log_file = str(configure_logging(dirs["logs"]))
    else:
        recordings = recordings or Path("recordings")
        data_dir = recordings.resolve().parent

    config = load_config(
        resolve_resource_path("configs/default_system.json") if is_frozen() else None
    )
    with ThreadingHTTPServer((args.host, args.port), BridgeHandler) as server:
        server.service = BridgeService(recordings, config)
        server.static_dir = None if args.no_static else args.static_dir.resolve()
        ready = dict(
            host=args.host, port=server.server_address[1], pid=os.getpid(), data_dir=str(data_dir)
        )
        server.system_info = dict(
            **ready,
            version="0.2.0",
            frozen=is_frozen(),
            platform=sys.platform,
            recordings_dir=str(recordings.resolve()),
            log_file=log_file,
        )
        logger.info("Bridge listening on %s:%d", args.host, ready["port"])
        serve(server, ready, args.port_file)


if __name__ == "__main__":
    main()
