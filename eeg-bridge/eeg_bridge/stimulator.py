"""Bench protocol. The application instantiates only MockDriver."""

from binascii import crc_hqx
from enum import IntEnum
from struct import Struct
from threading import Event, RLock, Thread
from time import monotonic
from .config import Limits
from .types import FESCommand, SafetyStatus

HEADER = Struct(">2sBBHH")
TRAIN = Struct(">BBBHHHIII")


class Message(IntEnum):
    HEARTBEAT = 1
    SET_OUTPUT = 2
    STOP_OUTPUT = 3
    ESTOP = 4
    ACK = 5
    FAULT = 6


class ProtocolError(ValueError):
    pass


class MagicError(ProtocolError):
    pass


class TruncatedFrame(ProtocolError):
    pass


class CRCError(ProtocolError):
    pass


def crc16(data: bytes) -> int:
    return crc_hqx(data, 0xFFFF)


def _check(kind, length):
    try:
        kind = Message(kind)
    except ValueError as exc:
        raise ProtocolError("unknown type") from exc
    if kind == Message.FAULT:
        if length > 256:
            raise ProtocolError("fault length")
    elif length != (21 if kind == Message.SET_OUTPUT else 0):
        raise ProtocolError("payload length")
    return kind


def encode_frame(kind, seq, payload=b""):
    if (
        type(kind) not in (int, Message)
        or type(seq) is not int
        or not 0 <= seq <= 0xFFFF
    ):
        raise ProtocolError("invalid type or sequence")
    _check(kind, len(payload))
    data = HEADER.pack(b"\xaa\x55", 1, kind, seq, len(payload)) + payload
    return data + crc16(data).to_bytes(2, "big")


def decode_frame(frame):
    if len(frame) < 8:
        raise TruncatedFrame("missing header")
    magic, v, kind, seq, n = HEADER.unpack_from(frame)
    if magic != b"\xaa\x55":
        raise MagicError("magic")
    if v != 1:
        raise ProtocolError("version")
    if len(frame) < 10 + n:
        raise TruncatedFrame("missing bytes")
    if len(frame) > 10 + n:
        raise ProtocolError("extra bytes")
    if crc16(frame[:-2]) != int.from_bytes(frame[-2:], "big"):
        raise CRCError("CRC")
    return _check(kind, n), seq, frame[8:-2]


def pack_train(c: FESCommand):
    Limits().validate(c, c.current_ma)
    return TRAIN.pack(
        1,
        c.channel,
        5,
        c.current_ua,
        c.width_us,
        c.frequency_hz,
        c.duration_ms,
        c.ramp_up_ms,
        c.ramp_down_ms,
    )


class MockDriver:
    def __init__(self):
        self.requests = []

    def exchange(self, frame):
        kind, seq, payload = decode_frame(frame)
        self.requests.append((kind, seq, payload))
        return encode_frame(Message.ACK, seq)


class SerialDriver:
    realtime = True

    def __init__(self, port):
        if isinstance(port, str):
            import serial

            port = serial.Serial(port, 115200, timeout=0.2, write_timeout=0.2)
        self.port = port

    def exchange(self, frame):
        if self.port.write(frame) != len(frame):
            raise TimeoutError("short write")
        header = self.port.read(8)
        if len(header) != 8:
            raise TruncatedFrame("ACK timeout")
        length = HEADER.unpack(header)[-1]
        if length > 256:
            raise ProtocolError("oversized response")
        return header + self.port.read(length + 2)


class SafetyInterlock:
    def __init__(self, driver, limits=Limits(), clock=monotonic):
        self.driver, self.limits, self.clock = driver, limits, clock
        self.seq = 0
        self.lock = RLock()
        self.beat = None
        self.last = None
        self.until = 0.0
        self.latched = False
        self.fault = ""
        self.closed = Event()
        if getattr(driver, "realtime", False):
            Thread(target=self._monitor, daemon=True).start()

    def _monitor(self):
        while not self.closed.wait(min(0.02, self.limits.watchdog_s / 10)):
            try:
                self.status()
            except Exception:
                # _request has already latched and attempted emergency shutdown.
                continue

    def _send(self, kind, payload=b""):
        self.seq = (self.seq + 1) % 65536
        reply = self.driver.exchange(encode_frame(kind, self.seq, payload))
        if decode_frame(reply) != (Message.ACK, self.seq, b""):
            raise ProtocolError("unexpected ACK or FAULT")

    def _disable(self):
        self.last = self.beat = None
        self.until = 0.0

    def _request(self, kind, payload=b""):
        if self.closed.is_set():
            raise RuntimeError("closed")
        try:
            self._send(kind, payload)
        except Exception as exc:
            self._disable()
            self.latched = True
            self.fault = str(exc) or "通信失败"
            if kind != Message.ESTOP:
                try:
                    self._send(Message.ESTOP)
                except Exception as stop_error:
                    self.fault += f" · 急停应答失败 {stop_error}"
            raise

    def _expire(self):
        if self.beat is not None and self.clock() - self.beat > self.limits.watchdog_s:
            self.stop()
            self.fault = "看门狗超时"

    def status(self):
        with self.lock:
            self._expire()
            return SafetyStatus(
                self.latched,
                self.beat is not None,
                self.clock() < self.until,
                self.fault,
            )

    def heartbeat(self):
        with self.lock:
            if self.latched:
                raise RuntimeError("急停已锁存")
            self._expire()
            prior = self.beat
            self._request(Message.HEARTBEAT)
            now = self.clock()
            if prior is not None and now - prior > self.limits.watchdog_s:
                self._expire()
                raise TimeoutError("heartbeat expired")
            self.beat = now
            self.fault = ""

    def submit(self, c: FESCommand):
        with self.lock:
            if not self.status().authorized or self.latched:
                raise RuntimeError("未获授权")
            prev = (
                self.last.current_ma
                if self.last and self.last.channel == c.channel
                else 0
            )
            self.limits.validate(c, prev)
            start = self.clock()
            self._request(Message.SET_OUTPUT, pack_train(c))
            self.last = c
            self.until = start + c.duration_ms / 1000
            self._expire()
            if self.beat is None:
                raise TimeoutError("expired during submission")

    def stop(self):
        with self.lock:
            self._disable()
            self._request(Message.STOP_OUTPUT)

    def estop(self):
        with self.lock:
            self.latched = True
            self._disable()
            self._request(Message.ESTOP)

    def clear_estop(self, operator_id):
        with self.lock:
            if not self.latched:
                raise RuntimeError("急停未锁存")
            if not isinstance(operator_id, str) or not operator_id.strip():
                raise ValueError("请输入操作员编号")
            self.stop()
            self.latched = False
            self.fault = ""

    def close(self):
        with self.lock:
            if self.closed.is_set():
                return
            try:
                self.stop()
            finally:
                self.closed.set()
                if isinstance(self.driver, SerialDriver):
                    self.driver.port.close()
