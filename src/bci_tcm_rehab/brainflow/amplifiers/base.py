"""Pull-based acquisition. Each successful recv dispatches exactly once."""

from abc import ABC, abstractmethod

from ...config import EEGConfig
from ...types import EEGChunk, MarkerEvent
from ..marker import Marker
from ..ring_buffer import RingBuffer
from ..workers import ProcessWorker


class BaseAmplifier(ABC):
    def __init__(self, config: EEGConfig) -> None:
        self.config = config
        self.buffer = RingBuffer(len(config.channels), round(config.fs * 10))
        self.marker = Marker()
        self.workers: dict[str, ProcessWorker] = {}
        self.running = False

    def register_worker(self, name: str, worker: ProcessWorker) -> None:
        if self.running or name in self.workers:
            raise RuntimeError("register unique workers before start")
        self.workers[name] = worker

    def start(self) -> None:
        if self.running:
            return
        for worker in self.workers.values():
            worker.start()
        self.running = True

    def stop(self) -> None:
        if self.running:
            self.running = False
            for worker in self.workers.values():
                worker.stop()

    def _detect_event(self, chunk: EEGChunk) -> tuple[MarkerEvent, ...]:
        return self.marker.drain(chunk.start_index, chunk.end_index)

    def recv(self, n: int | None = None) -> EEGChunk:
        if not self.running:
            raise RuntimeError("amplifier stopped")
        chunk = self._read(self.config.chunk_samples if n is None else n)
        self.buffer.append(chunk)
        events = self._detect_event(chunk)
        for worker in self.workers.values():
            worker.put(chunk, events)
        return chunk

    @abstractmethod
    def _read(self, n: int) -> EEGChunk:
        """Read the next packet or synthesize n samples."""
