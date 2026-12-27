"""Sample-major μV blocks on one absolute sample clock."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from struct import Struct
import numpy as np
from .config import MONTAGE
from .gestures import GESTURES, contralateral
from .stimulator import crc16


@dataclass(frozen=True)
class Marker:
    sample: int
    label: str
    trial: int


@dataclass
class Packet:
    first: int
    data: np.ndarray
    impedance: np.ndarray
    bad: np.ndarray
    pulses: np.ndarray


class BaseAmplifier(ABC):
    @abstractmethod
    def recv(self, n: int) -> Packet: ...


class RingBuffer:
    def __init__(self, capacity, channels=8):
        if capacity < 1 or channels < 1:
            raise ValueError("empty ring buffer")
        self.data = np.empty((capacity, channels))
        self.end = None
        self.count = 0

    def _indices(self, end, size):
        # The wire clock is u64. Reduce before arange to avoid a float index
        # when the absolute sample number exceeds the native signed range.
        start = (end - size) % len(self.data)
        return (start + np.arange(size)) % len(self.data)

    def append(self, packet: Packet):
        if self.end is not None and self.end != packet.first:
            raise ValueError("sample clock gap")
        if packet.data.shape[1:] != self.data.shape[1:] or not len(packet.data):
            raise ValueError("invalid sample block")
        end = packet.first + len(packet.data)
        block = packet.data[-len(self.data) :]
        self.data[self._indices(end, len(block))] = block
        self.end = end
        self.count = min(len(self.data), self.count + len(block))

    def last(self, n):
        if n > self.count or n <= 0:
            raise ValueError("incomplete window")
        return self.data[self._indices(self.end, n)]


class EEGPacketError(ValueError):
    pass


class UltraMicroEEG(BaseAmplifier):
    header = Struct("<2sBBHQI")

    def __init__(self, channels=8, limit=20):
        self.channels, self.limit = channels, limit
        self.buffer = bytearray()

    def feed(self, fragment):
        self.buffer.extend(fragment)

    def recv(self, n=25):
        if len(self.buffer) < 18:
            raise BlockingIOError
        magic, v, c, size, first, mask = self.header.unpack_from(self.buffer)
        if (
            magic != b"UM"
            or v != 1
            or not 1 <= c <= 32
            or c != self.channels
            or not 1 <= size <= 4096
            or mask >> c
        ):
            raise EEGPacketError("invalid header")
        length = 20 + 4 * c * (1 + size)
        if len(self.buffer) < length:
            raise BlockingIOError
        frame = bytes(self.buffer[:length])
        if crc16(frame[:-2]) != int.from_bytes(frame[-2:], "little"):
            raise EEGPacketError("CRC")
        del self.buffer[:length]
        values = np.frombuffer(
            frame, dtype="<f4", offset=18, count=c * (size + 1)
        ).reshape(-1, c)
        z = values[0]
        bad = (
            ~np.isfinite(z)
            | (z < 0)
            | (z > self.limit)
            | ((mask >> np.arange(c)) & 1).astype(bool)
        )
        return Packet(first, values[1:], z, bad, np.zeros(size, bool))


class SyntheticMIEEG(BaseAmplifier):
    def __init__(self, gesture="hand_open", side="right", seed=42, fs=250):
        self.rng = np.random.default_rng(seed)
        self.fs = fs
        self.first = 0
        self.phase = self.rng.uniform(0, 2 * np.pi, (4, 8))
        self.target = MONTAGE.index(contralateral(side))
        self.channel = GESTURES[gesture].channel
        self.impedance = self.rng.uniform(4, 12, 8)
        self.strength = 1.0

    def recv(self, n=25, phase="rest", stim_hz=0, stim_start=0):
        idx = np.arange(self.first, self.first + n)
        t = idx[:, None] * 2 * np.pi / self.fs
        amp = np.ones(8)
        if phase == "imagery":
            amp[self.target] = 1 - self.strength * (0.83 - 0.035 * self.channel)
            amp[5 + (self.target == 4)] = 1 - 0.45 * self.strength
            amp[3] = 1 - 0.06 * self.channel * self.strength
        elif phase == "post_resting":
            amp[self.target] = 0.91
        a, b, c, d = self.phase
        x = (
            amp * (12 * np.sin(10 * t + a) + 7 * np.sin(21 * t + b))
            + 4 * np.sin(6 * t + c)
            + 2 * np.sin(50 * t + d)
        )
        x += self.rng.normal(0, 2.6, x.shape)
        pulses = (idx - stim_start) * stim_hz % self.fs < stim_hz
        x[pulses] += 350.0
        self.first += n
        return Packet(int(idx[0]), x, self.impedance.copy(), np.zeros(8, bool), pulses)
