"""Synchronous, sequence-checked transactions. Use SafetyInterlock for output."""

from threading import Lock
from typing import Protocol

from .protocol import HEADER, MessageType, ProtocolError, decode_command, decode_frame, encode_frame


class Transport(Protocol):
    def exchange(self, request: bytes) -> bytes: ...
    def close(self) -> None: ...


class MockStimulatorTransport:
    def __init__(self) -> None:
        self.frames: list[bytes] = []
        self.closed = False

    def exchange(self, request: bytes) -> bytes:
        if self.closed:
            raise OSError("transport closed")
        frame = decode_frame(request)
        if frame.msg_type is MessageType.SET_OUTPUT:
            decode_command(frame.payload)
        self.frames.append(request)
        return encode_frame(MessageType.ACK, frame.seq)

    def close(self) -> None:
        self.closed = True


class SerialStimulatorTransport:
    def __init__(self, port: str, timeout_s: float = 0.2) -> None:
        import serial

        if not 0 < timeout_s <= 1:
            raise ValueError("invalid serial timeout")
        self.port = serial.Serial(port, 115200, timeout=timeout_s, write_timeout=timeout_s)

    def exchange(self, request: bytes) -> bytes:
        if self.port.write(request) != len(request):
            raise OSError("short serial write")
        header = self.port.read(HEADER.size)
        if len(header) != HEADER.size:
            raise TimeoutError("incomplete response header")
        length = HEADER.unpack(header)[-1]
        if length > 256:
            raise ProtocolError("oversize reply")
        return header + self.port.read(length + 2)

    def close(self) -> None:
        self.port.close()


class StimulatorDriver:
    def __init__(self, transport: Transport | None = None) -> None:
        self.transport = transport if transport is not None else MockStimulatorTransport()
        self._seq = 0
        self._lock = Lock()

    def _send(self, kind: MessageType, payload: bytes = b"") -> None:
        with self._lock:
            self._seq = (self._seq + 1) & 0xFFFF
            reply = decode_frame(self.transport.exchange(encode_frame(kind, self._seq, payload)))
            if reply.seq != self._seq or reply.msg_type is not MessageType.ACK or reply.payload:
                raise ProtocolError(f"expected empty ACK #{self._seq}, got {reply}")

    def stop_output(self) -> None:
        self._send(MessageType.STOP_OUTPUT)

    def estop(self) -> None:
        self._send(MessageType.ESTOP)

    def close(self) -> None:
        self.transport.close()
