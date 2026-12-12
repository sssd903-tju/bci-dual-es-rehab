"""Bounded, contiguous, thread-safe EEG history."""

from threading import RLock

import numpy as np

from ..types import EEGChunk


class RingBuffer:
    def __init__(self, n_channels: int, capacity: int) -> None:
        if min(n_channels, capacity) < 1:
            raise ValueError("invalid ring dimensions")
        self.capacity = capacity
        self._x = np.empty((n_channels, capacity))
        self._t = np.empty(capacity)
        self._mask = np.empty(capacity, bool)
        self._bad: list[tuple[str, ...]] = [()] * capacity
        self._size = self._end = 0
        self._lock = RLock()

    def __len__(self) -> int:
        with self._lock:
            return self._size

    def append(self, chunk: EEGChunk) -> None:
        with self._lock:
            if chunk.data.shape[0] != self._x.shape[0]:
                raise ValueError("montage changed")
            if self._size and (
                chunk.start_index != self._end
                or chunk.timestamps[0] <= self._t[(self._end - 1) % self.capacity]
            ):
                raise ValueError("sample or timestamp discontinuity")
            n = min(chunk.data.shape[1], self.capacity)
            indices = np.arange(chunk.end_index - n, chunk.end_index) % self.capacity
            self._x[:, indices] = chunk.data[:, -n:]
            self._t[indices] = chunk.timestamps[-n:]
            self._mask[indices] = chunk.artifact[-n:]
            for i in indices:
                self._bad[i] = chunk.bad_channels
            self._size = min(self._size + n, self.capacity)
            self._end = chunk.end_index

    def latest(self, n: int | None = None) -> EEGChunk:
        with self._lock:
            count = self._size if n is None else n
            if not 0 < count <= self._size:
                raise ValueError("window unavailable")
            start = self._end - count
            idx = np.arange(start, self._end) % self.capacity
            bad = tuple(sorted({ch for i in idx for ch in self._bad[i]}))
            return EEGChunk(self._x[:, idx], self._t[idx], start, self._mask[idx], bad)
