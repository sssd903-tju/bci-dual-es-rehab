"""Optional adapters for MetaBCI sample rows and running ProcessWorker queues."""

from importlib import import_module
from importlib.util import find_spec
from typing import Protocol

import numpy as np
from numpy.typing import ArrayLike

from ..config import EEGConfig
from ..types import EEGChunk, MarkerEvent, Samples
from .amplifiers.base import BaseAmplifier
from .workers import ProcessWorker


def available() -> bool:
    return find_spec("metabci") is not None


def require_metabci() -> None:
    if not available():
        raise ImportError("install the metabci extra to use the external runtime")
    import_module("metabci.brainflow.amplifiers")
    import_module("metabci.brainflow.workers")


class SampleSource(Protocol):
    def recv(self) -> ArrayLike: ...


class EpochSink(Protocol):
    def put(self, data: Samples) -> None: ...


class MetaBCIAmplifier(BaseAmplifier):
    """Wrap a connected MetaBCI source. Last column carries integer event codes."""

    def __init__(self, source: SampleSource, config: EEGConfig, scale_uv: float = 1e6) -> None:
        super().__init__(config)
        self.source = source
        self.scale_uv = scale_uv
        self.index = 0

    def _read(self, n: int) -> EEGChunk:
        rows = np.asarray(self.source.recv(), dtype=float)
        if not rows.size:
            raise BlockingIOError("no samples")
        if rows.ndim != 2 or rows.shape[1] != len(self.config.channels) + 1:
            raise ValueError("expected channel columns followed by a trigger")
        for i in np.flatnonzero(rows[:, -1]):
            self.marker.push(MarkerEvent(self.index + int(i), str(int(rows[i, -1]))))
        times = (self.index + np.arange(len(rows))) / self.config.fs
        chunk = EEGChunk(rows[:, :-1].T * self.scale_uv, times, self.index)
        self.index = chunk.end_index
        return chunk


class MetaBCIWorker(ProcessWorker):
    """Forward native chunks to an externally managed worker, including triggers."""

    def __init__(self, sink: EpochSink, codes: dict[str, int] | None = None) -> None:
        super().__init__()
        self.sink = sink
        self.codes = codes or {}

    def consume(self, chunk: EEGChunk, events: tuple[MarkerEvent, ...]) -> None:
        labels = np.zeros(len(chunk.timestamps))
        for event in events:
            labels[event.sample_index - chunk.start_index] = (
                self.codes[event.label] if event.label in self.codes else int(event.label)
            )
        self.sink.put(np.column_stack((chunk.data.T * 1e-6, labels)))
