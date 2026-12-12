"""Local REST/SSE adapter and optional production console."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from .service import BridgeService


def encode(data: object) -> bytes:
    return json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode(
        "utf-8"
    )


class BridgeHandler(BaseHTTPRequestHandler):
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8780)
    parser.add_argument("--recordings", type=Path, default=Path("recordings"))
    parser.add_argument("--static-dir", type=Path, default=Path("clinical-console/dist"))
    parser.add_argument("--no-static", action="store_true")
    args = parser.parse_args()
    with ThreadingHTTPServer((args.host, args.port), BridgeHandler) as server:
        server.service = BridgeService(args.recordings)
        server.static_dir = None if args.no_static else args.static_dir.resolve()
        print(f"智针脑康 · 模拟桥服务 http://{args.host}:{args.port}")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.service.close()


if __name__ == "__main__":
    main()
