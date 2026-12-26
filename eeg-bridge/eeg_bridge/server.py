"""Loopback research demo. One state owner, independent SSE subscribers."""

import json
import mimetypes
import threading
import time
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, unquote
from .decoder import calibrate, CSPModel
from .gestures import GESTURES
from .patient_store import PatientStore, save_json
from .session_engine import SessionEngine
from .types import GestureId

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "clinical-console/dist"


def encode(data):
    return json.dumps(
        data, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode()


def sse(snapshot):
    return b"data: " + encode(snapshot) + b"\n\n"


class Service:
    def __init__(self, root):
        self.store = PatientStore(root)
        self.engine = SessionEngine(root)
        self.models = {}
        self.lock = threading.RLock()

    def tick(self):
        with self.lock:
            self.engine.tick()

    def dispatch(self, method, url, body=None):
        with self.lock:
            try:
                parts = urlsplit(url)
                params = (
                    {k: v[-1] for k, v in parse_qs(parts.query).items()}
                    if method == "GET"
                    else body
                )
                if not isinstance(params, dict):
                    raise ValueError("需要 JSON 对象")
                result = self._route(method, parts.path, params)
                if result is None:
                    return 404, {"error": "接口不存在"}
                return 200, result
            except (
                ValueError,
                TypeError,
                KeyError,
                RuntimeError,
                FileNotFoundError,
            ) as exc:
                return 400, {"error": str(exc)}
            except OSError:
                return 500, {"error": "本地存储不可用"}

    def _route(self, method, path, d):
        e = self.engine
        cfg = e.cfg
        if method == "GET":
            if path == "/api/state":
                return e.snapshot()
            if path == "/api/bootstrap":
                return dict(
                    config=asdict(cfg),
                    gestures=list(map(asdict, GESTURES.values())),
                    patients=list(map(asdict, self.store.records.values())),
                    state=e.snapshot(),
                )
            if path in ("/api/history", "/api/report"):
                patient = self.store.get(d["patient_id"])
                folder = self.store.root / patient.patient_id
                rows = []
                for file in sorted(folder.glob("*/session.json"), reverse=True):
                    row = json.loads(file.read_text())
                    report = file.with_name("eeg1_handoff.json")
                    ready = report.is_file() and row["status"] == "complete"
                    if (
                        path == "/api/report"
                        and ready
                        and row["session_id"] == d["session_id"]
                    ):
                        return json.loads(report.read_text())
                    row.pop("events")
                    rows.append(row | dict(ready=ready))
                return rows if path == "/api/history" else None
            return None

        if method != "POST":
            return None
        if path == "/api/patients":
            if e.running:
                raise ValueError("训练中档案已锁定")
            return asdict(self.store.save(**d))
        if path.startswith("/api/calibration/") or path == "/api/session/start":
            patient = self.store.get(d["patient_id"])
            gesture = GestureId(d["gesture_id"])
            key = (patient.patient_id, patient.affected_side, gesture)
            folder = self.store.root / patient.patient_id / "models"
            file = folder / f"{patient.affected_side}-{gesture}.npz"
            if path == "/api/session/start":
                e.start(
                    patient,
                    model=self.models.get(key, (None,))[0],
                    **{k: v for k, v in d.items() if k != "patient_id"},
                )
                return e.snapshot()
            if e.running and path != "/api/calibration/status":
                raise ValueError("训练中不可校准")
            if path == "/api/calibration/run":
                self.models[key] = calibrate(gesture, patient.affected_side)
            elif path == "/api/calibration/save":
                if key not in self.models:
                    raise ValueError("请先校准")
                folder.mkdir(exist_ok=True, parents=True)
                model, stats = self.models[key]
                model.save(file)
                save_json(file.with_suffix(".json"), stats)
            elif path == "/api/calibration/load":
                self.models[key] = (
                    CSPModel.load(file),
                    json.loads(file.with_suffix(".json").read_text()),
                )
            elif path == "/api/calibration/reset":
                self.models.pop(key, None)
            elif path != "/api/calibration/status":
                return None
            return dict(
                saved=file.exists(), stats=self.models.get(key, (None, None))[1]
            )
        if path == "/api/session/pause":
            e.pause()
        elif path == "/api/session/resume":
            e.resume()
        elif path == "/api/session/stop":
            e.abort()
        elif path == "/api/estop":
            e.abort("急停锁存", True)
        elif path == "/api/clear-estop":
            e.interlock.clear_estop(d["operator_id"])
        else:
            return None
        return e.snapshot()


def static_file(path, root=DIST):
    path = unquote(urlsplit(path).path)
    target = (root / (path.lstrip("/") or "index.html")).resolve()
    if not target.is_relative_to(root.resolve()) or not target.is_file():
        return None
    return target


def handler(service):
    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, data, mime="application/json"):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def api(self, body=None):
            code, data = service.dispatch(self.command, self.path, body)
            self.reply(code, encode(data))

        def do_GET(self):
            if self.path == "/api/stream":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache, no-transform")
                self.send_header("X-Accel-Buffering", "no")
                self.end_headers()
                try:
                    while True:
                        self.wfile.write(sse(service.dispatch("GET", "/api/state")[1]))
                        self.wfile.flush()
                        time.sleep(0.1)
                except (BrokenPipeError, ConnectionResetError):
                    return
            elif self.path.startswith("/api/"):
                self.api()
            elif file := static_file(self.path):
                self.reply(
                    200,
                    file.read_bytes(),
                    mimetypes.guess_type(file.name)[0] or "application/octet-stream",
                )
            else:
                self.send_error(404)

        def do_POST(self):
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if (
                    self.headers.get_content_type() != "application/json"
                    or not 0 <= size <= 65536
                ):
                    raise ValueError
                body = json.loads(self.rfile.read(size) or b"{}")
            except ValueError:
                self.reply(400, encode({"error": "无效 JSON"}))
                return
            self.api(body)

    return Handler


def main():
    service = Service(ROOT / "recordings")
    done = threading.Event()

    def loop():
        while not done.is_set():
            start = time.monotonic()
            try:
                service.tick()
            except Exception as exc:
                with service.lock:
                    service.engine.abort(f"异常终止 {exc}", True)
                print("Acquisition fault", exc, flush=True)
                # A new session rebuilds the source and DSP state. Keep the worker
                # available for recovery after explicit operator acknowledgement.
                while service.engine.interlock.latched:
                    if done.wait(0.1):
                        return
            done.wait(max(0, 0.1 - (time.monotonic() - start)))

    with ThreadingHTTPServer(("127.0.0.1", 8780), handler(service)) as http:
        worker = threading.Thread(target=loop, daemon=True)
        worker.start()
        print("MI-FES · simulation only · http://127.0.0.1:8780", flush=True)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            done.set()
            worker.join()
            service.engine.abort("服务关闭")
            service.engine.interlock.close()


if __name__ == "__main__":
    main()
