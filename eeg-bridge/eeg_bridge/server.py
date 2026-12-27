"""Loopback research demo. One state owner, independent SSE subscribers."""

import argparse
import json
import logging
import math
import mimetypes
import os
import re
import signal
import threading
import time
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, unquote
from .config import number
from .decoder import calibrate, CSPModel
from .gestures import GESTURES
from .modes.teas_deqi_contract import load_handoff
from .patient_store import PatientStore, atomic_path, save_json
from .session_engine import SessionEngine
from .types import GestureId, ProtocolArm

LOG = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "clinical-console/dist"
CONSOLE_ORIGINS = {
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
    "http://127.0.0.1:5173",
    "http://localhost:5173",
    "http://127.0.0.1:8780",
    "http://localhost:8780",
}


def encode(data):
    return json.dumps(
        data, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode()


def sse(snapshot):
    return b"data: " + encode(snapshot) + b"\n\n"


def recording(path, patient_id):
    row = json.loads(path.read_text(encoding="utf8"))
    if (
        not isinstance(row, dict)
        or row["patient_id"] != patient_id
        or row["session_id"] != path.parent.name
        or row["status"] not in ("complete", "aborted")
        or row["affected_side"] not in ("left", "right")
        or not isinstance(row["started_at"], str)
        or not isinstance(row["results"], list)
        or not all(
            isinstance(t, dict) and type(t.get("hit")) is bool for t in row["results"]
        )
    ):
        raise ValueError("训练记录无效")
    number(row["trials"], 1, 100, True)
    GestureId(row["gesture_id"])
    ProtocolArm(row["protocol_arm"])
    row.pop("events", None)
    encode(row)  # Reject non-finite numbers and invalid Unicode in local files.
    return row


def matching_report(path, row):
    if row["status"] != "complete" or path.is_symlink() or not path.is_file():
        return None
    report = asdict(load_handoff(path))
    keys = ("patient_id", "session_id", "protocol_arm", "gesture_id", "affected_side")
    metrics = report["mi_fes_metrics"]
    if (
        any(row[k] != report[k] for k in keys)
        or metrics["trials_total"] != row["trials"]
        or len(row["results"]) != row["trials"]
        or metrics["trials_triggered"] != sum(t["hit"] for t in row["results"])
    ):
        raise ValueError("报告与训练记录不匹配")
    encode(report)
    return report


def history(folder, session_id=None):
    rows = []
    for file in sorted(folder.glob("*/session.json"), reverse=True):
        if session_id is not None and session_id != file.parent.name:
            continue
        if file.parent.is_symlink() or file.is_symlink():
            continue
        try:
            row = recording(file, folder.name)
        except (KeyError, TypeError, ValueError, RecursionError):
            if session_id is not None:
                raise ValueError("训练记录无效") from None
            LOG.warning("Skipping invalid session %s", file.parent.name)
            continue
        try:
            report = matching_report(file.with_name("eeg1_handoff.json"), row)
        except (ValueError, RecursionError):
            if session_id is not None:
                raise ValueError("训练报告无效") from None
            LOG.warning("Ignoring invalid report for %s", file.parent.name)
            report = None
        if session_id is not None:
            return report
        rows.append(row | dict(ready=report is not None))
    return rows if session_id is None else None


def load_stats(path):
    stats = json.loads(path.read_text(encoding="utf8"))
    if not isinstance(stats, dict) or set(stats) != {"cv", "epochs", "erd_db"}:
        raise ValueError("校准结果无效")
    number(stats["cv"], 0, 1)
    number(stats["epochs"], 1, 2**53 - 1, True)
    if type(stats["erd_db"]) not in (int, float) or not math.isfinite(stats["erd_db"]):
        raise ValueError("校准结果无效")
    return stats


class Service:
    def __init__(self, root):
        self.store = PatientStore(root)
        self.engine = SessionEngine(root)
        self.models = {}
        self.lock = threading.RLock()
        self.closed = threading.Event()
        self.snapshot_seq = 0
        self.acquisition_failed = False

    def close(self):
        with self.lock:
            if self.closed.is_set():
                return
            self.closed.set()
            try:
                # Abort stops active output before writing the partial recording.
                self.engine.abort("服务关闭")
            finally:
                self.engine.interlock.close()

    def tick(self):
        with self.lock:
            if self.closed.is_set() or self.acquisition_failed:
                return
            try:
                self.engine.tick()
            except Exception as exc:
                # Latch before releasing the lock. If writing the partial recording
                # also fails, the worker must still be available after an explicit
                # clear and a new session with a fresh source.
                self.acquisition_failed = True
                try:
                    self.engine.abort(f"异常终止 {exc}", True)
                except Exception:
                    LOG.exception("Unable to finalize failed acquisition")
                LOG.exception("Acquisition fault")

    def _snapshot(self):
        # REST and SSE can arrive out of order, even at the same sample index.
        self.snapshot_seq += 1
        return self.engine.snapshot() | {"snapshot_seq": self.snapshot_seq}

    def dispatch(self, method, url, body=None):
        try:
            parts = urlsplit(url)
            params = (
                {k: v[-1] for k, v in parse_qs(parts.query).items()}
                if method == "GET"
                else body
            )
            if not isinstance(params, dict):
                raise ValueError("需要 JSON 对象")
            read_history = method == "GET" and parts.path in (
                "/api/history",
                "/api/report",
            )
            with self.lock:
                if self.closed.is_set():
                    return 503, {"error": "服务已关闭"}
                if read_history:
                    patient = self.store.get(params["patient_id"])
                else:
                    result = self._route(method, parts.path, params)
            # Session manifests are published atomically. Reading an entire archive
            # must never hold up acquisition, shutdown or an emergency stop.
            if read_history:
                session_id = (
                    params["session_id"] if parts.path == "/api/report" else None
                )
                result = history(self.store.root / patient.patient_id, session_id)
            if result is None:
                return 404, {"error": "接口不存在"}
            return 200, result
        except FileNotFoundError:
            return 404, {"error": "本地文件不存在"}
        except (ValueError, TypeError, KeyError, RuntimeError, OverflowError) as exc:
            return 400, {"error": str(exc)}
        except OSError:
            return 500, {"error": "本地存储不可用"}

    def _route(self, method, path, d):
        e = self.engine
        cfg = e.cfg
        if method == "GET":
            if path == "/api/state":
                return self._snapshot()
            if path == "/api/bootstrap":
                return dict(
                    config=asdict(cfg),
                    gestures=list(map(asdict, GESTURES.values())),
                    patients=list(map(asdict, self.store.records.values())),
                    state=self._snapshot(),
                )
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
            if path == "/api/session/start":
                e.start(
                    patient,
                    model=self.models.get(key, (None,))[0],
                    **{k: v for k, v in d.items() if k != "patient_id"},
                )
                self.acquisition_failed = False
                return self._snapshot()
            if e.running and path != "/api/calibration/status":
                raise ValueError("训练中不可校准")
            if patient.archived and path != "/api/calibration/status":
                raise ValueError("已归档患者不可校准")
            folder = self.store.root / patient.patient_id / "models"
            file = folder / f"{patient.affected_side}-{gesture}.npz"
            stats_path = file.with_suffix(".json")
            if any(p.is_symlink() for p in (folder, file, stats_path)):
                raise ValueError("无效模型路径")
            if path == "/api/calibration/run":
                self.models[key] = calibrate(gesture, patient.affected_side)
            elif path == "/api/calibration/save":
                if key not in self.models:
                    raise ValueError("请先校准")
                folder.mkdir(exist_ok=True, parents=True)
                model, stats = self.models[key]
                with atomic_path(file) as tmp:
                    model.save(tmp)
                    save_json(stats_path, stats)
            elif path == "/api/calibration/load":
                self.models[key] = CSPModel.load(file), load_stats(stats_path)
            elif path == "/api/calibration/reset":
                self.models.pop(key, None)
            elif path != "/api/calibration/status":
                return None
            return dict(
                saved=file.is_file() and stats_path.is_file(),
                stats=self.models.get(key, (None, None))[1],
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
            if e.running:
                raise ValueError("当前没有可解除的急停锁存")
            e.interlock.clear_estop(d["operator_id"])
        else:
            return None
        return self._snapshot()


def static_file(path, root=DIST):
    try:
        path = unquote(urlsplit(path).path)
        target = (root / (path.lstrip("/") or "index.html")).resolve()
        if not target.is_relative_to(root.resolve()) or not target.is_file():
            return None
        return target
    except (OSError, RuntimeError, ValueError):
        return None


def handler(service, serve_static=True):
    class Handler(BaseHTTPRequestHandler):
        def handle(self):
            try:
                super().handle()
            except (ConnectionError, TimeoutError):
                # A closed tab can interrupt any response, including SSE headers.
                return

        def parse_request(self):
            if not super().parse_request():
                return False
            hosts = self.headers.get_all("Host", [])
            origins = self.headers.get_all("Origin", [])
            # CORS response headers alone don't prevent a request from executing.
            invalid_host = len(hosts) > 1 or (
                hosts
                and not re.fullmatch(
                    r"(127\.0\.0\.1|localhost)(:\d{1,5})?", hosts[0].lower()
                )
            )
            invalid_origin = len(origins) > 1 or (
                origins and self.path.startswith("/api/") and not self.console_origin()
            )
            if invalid_host or invalid_origin:
                self.send_error(403)
                return False
            return True

        def console_origin(self):
            if not getattr(self, "path", "").startswith("/api/"):
                return None
            origin = getattr(self, "headers", {}).get("Origin")
            if origin in CONSOLE_ORIGINS:
                return origin
            if serve_static:
                # Vite preview proxies /api. Standalone serving may bind port 0.
                port = getattr(self.server, "server_port", 8780)
                suffix = "" if port == 80 else f":{port}"
                if origin in (
                    "http://127.0.0.1:4173",
                    "http://localhost:4173",
                    f"http://127.0.0.1{suffix}",
                    f"http://localhost{suffix}",
                ):
                    return origin
            return None

        def end_headers(self):
            if origin := self.console_origin():
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
            super().end_headers()

        def do_OPTIONS(self):
            if not self.console_origin():
                self.send_error(403)
                return
            self.send_response(204)
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()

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
            if self.path.partition("?")[0] == "/api/stream":
                code, state = service.dispatch("GET", "/api/state")
                if code != 200:
                    self.reply(code, encode(state))
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache, no-transform")
                self.send_header("X-Accel-Buffering", "no")
                self.end_headers()
                while code == 200 and not service.closed.is_set():
                    self.wfile.write(sse(state))
                    self.wfile.flush()
                    if service.closed.wait(0.1):
                        return
                    code, state = service.dispatch("GET", "/api/state")
            elif self.path.startswith("/api/"):
                self.api()
            elif serve_static and (file := static_file(self.path)):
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
                    or self.headers.get("Transfer-Encoding") is not None
                    or len(self.headers.get_all("Content-Length", [])) > 1
                    or not 0 <= size <= 65536
                ):
                    raise ValueError
                raw = self.rfile.read(size)
                if len(raw) != size:
                    raise ValueError
                body = json.loads(raw or b"{}")
                encode(body)  # Reject non-finite numbers and unpaired surrogates.
            except (ValueError, RecursionError):
                self.reply(400, encode({"error": "无效 JSON"}))
                return
            if self.path.startswith("/api/"):
                self.api(body)
            else:
                self.send_error(404)

    return Handler


def main(argv=None):
    parser = argparse.ArgumentParser(description="Local MI-FES simulation bridge")
    parser.add_argument(
        "--host", choices=("127.0.0.1", "localhost"), default="127.0.0.1"
    )
    parser.add_argument("--port", type=int, default=8780)
    parser.add_argument("--no-static", action="store_true")
    parser.add_argument("--recordings", type=Path, default=ROOT / "recordings")
    args = parser.parse_args(argv)
    service = Service(args.recordings)
    stopping = False

    def request_stop(*_):
        # Never take a lock or call shutdown() from the serving thread's handler.
        nonlocal stopping
        stopping = True

    def watch_parent():
        # A dedicated stdin pipe closes even if the desktop parent crashes.
        try:
            while os.read(0, 1024):
                pass
        finally:
            request_stop()

    def loop():
        while not stopping and not service.closed.is_set():
            start = time.monotonic()
            service.tick()
            service.closed.wait(max(0, 0.1 - (time.monotonic() - start)))

    previous = {
        sig: signal.signal(sig, request_stop) for sig in (signal.SIGTERM, signal.SIGINT)
    }
    worker = threading.Thread(target=loop, daemon=True)
    try:
        with ThreadingHTTPServer(
            (args.host, args.port), handler(service, serve_static=not args.no_static)
        ) as http:
            host, port = http.server_address
            print(
                "EEG_BRIDGE_READY",
                encode(dict(host=host, port=port, pid=os.getpid())).decode(),
                flush=True,
            )
            if not args.no_static:
                print(f"MI-FES · simulation only · http://{host}:{port}", flush=True)
            if os.getenv("EEG_BRIDGE_PARENT_PIPE") == "1":
                threading.Thread(target=watch_parent, daemon=True).start()
            worker.start()
            http.timeout = 0.1
            while not stopping:
                http.handle_request()
    finally:
        try:
            service.close()
        finally:
            if worker.is_alive():
                worker.join()
            for sig, original in previous.items():
                signal.signal(sig, original)


if __name__ == "__main__":
    main()
