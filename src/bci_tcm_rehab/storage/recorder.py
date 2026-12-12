"""Session-local audit trails and a channel-major EEG snapshot."""

from datetime import datetime, timezone
import json
from pathlib import Path
from uuid import uuid4

import numpy as np

from ..types import EEGChunk


class SessionRecorder:
    def __init__(self, root: str | Path, channels: tuple[str, ...], fs: float) -> None:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self.directory = Path(root) / f"{stamp}-{uuid4().hex[:10]}"
        self.directory.mkdir(parents=True)
        self.channels = channels
        self.fs = fs
        self._chunks: list[EEGChunk] = []
        for log in ("events.jsonl", "telemetry.jsonl"):
            (self.directory / log).touch()

    def _append(self, log: str, fields: dict[str, object]) -> None:
        with (self.directory / log).open("a", encoding="utf-8") as out:
            out.write(json.dumps(fields, ensure_ascii=False, allow_nan=False) + "\n")

    def event(self, sample: int, kind: str, **details: object) -> None:
        self._append(
            "events.jsonl", dict(sample=sample, time_s=sample / self.fs, kind=kind, **details)
        )

    def record(self, chunk: EEGChunk, **details: object) -> None:
        self._chunks.append(chunk)
        self._append(
            "telemetry.jsonl",
            dict(
                start=chunk.start_index,
                end=chunk.end_index,
                blanked=int(np.count_nonzero(chunk.artifact)),
                **details,
            ),
        )

    def finish(self, metadata: dict[str, object]) -> None:
        chunks = self._chunks
        np.savez_compressed(
            self.directory / "eeg_snapshot.npz",
            fs=self.fs,
            channels=self.channels,
            data=np.hstack([c.data for c in chunks])
            if chunks
            else np.empty((len(self.channels), 0)),
            timestamps=np.concatenate([c.timestamps for c in chunks]) if chunks else np.empty(0),
            artifact=np.concatenate([c.artifact for c in chunks]) if chunks else np.empty(0, bool),
        )
        (self.directory / "session_meta.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        chunks.clear()
