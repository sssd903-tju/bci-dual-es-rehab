"""Ultra-micro lab stream proposal. Feed arbitrary binary fragments in order."""

from binascii import crc_hqx
from collections import deque
from struct import Struct

import numpy as np

from ...config import EEGConfig
from ...types import EEGChunk, Samples
from .base import BaseAmplifier

HEADER = Struct("<2sBBHQI")
CRC = Struct("<H")


class EEGPacketError(ValueError):
    """Stream has lost integrity."""


def encode_packet(data: Samples, start: int, impedance_kohm: Samples, lead_off: int = 0) -> bytes:
    channels, count = data.shape
    imp = np.asarray(impedance_kohm, dtype="<f4")
    if imp.shape != (channels,):
        raise EEGPacketError("expected one impedance per channel")
    body = (
        HEADER.pack(b"UM", 1, channels, count, start, lead_off)
        + imp.tobytes()
        + np.asarray(data.T, dtype="<f4").tobytes()
    )
    return body + CRC.pack(crc_hqx(body, 0xFFFF))


class UltraMicroEEG(BaseAmplifier):
    def __init__(self, config: EEGConfig = EEGConfig()) -> None:
        super().__init__(config)
        self._stream = bytearray()
        self._ready: deque[EEGChunk] = deque()

    def feed(self, fragment: bytes) -> None:
        self._stream.extend(fragment)
        while len(self._stream) >= HEADER.size:
            magic, ver, ch, count, start, lead = HEADER.unpack_from(self._stream)
            if (
                magic != b"UM"
                or ver != 1
                or ch != len(self.config.channels)
                or not 1 <= count <= 4096
                or lead >> ch
            ):
                self._stream.clear()
                raise EEGPacketError("invalid packet header")
            size = HEADER.size + 4 * ch * (count + 1) + CRC.size
            if len(self._stream) < size:
                return
            frame = bytes(self._stream[:size])
            del self._stream[:size]
            if crc_hqx(frame[:-2], 0xFFFF) != CRC.unpack(frame[-2:])[0]:
                raise EEGPacketError("corrupt EEG packet")
            samples = np.frombuffer(frame, "<f4", ch * (count + 1), HEADER.size)
            bad = tuple(
                name
                for i, name in enumerate(self.config.channels)
                if lead & (1 << i) or not 0 <= samples[i] <= self.config.max_impedance_kohm
            )
            t = (start + np.arange(count)) / self.config.fs
            self._ready.append(
                EEGChunk(samples[ch:].reshape(count, ch).T, t, start, bad_channels=bad)
            )

    def _read(self, n: int) -> EEGChunk:
        if not self._ready:
            raise BlockingIOError("awaiting complete packet")
        return self._ready.popleft()
