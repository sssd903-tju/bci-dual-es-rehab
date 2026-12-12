"""Absolute sample marker queue, drained in half-open intervals."""

import heapq
from threading import Lock

from ..types import MarkerEvent


class Marker:
    def __init__(self) -> None:
        self._pending: list[MarkerEvent] = []
        self._cursor = 0
        self._lock = Lock()

    def push(self, event: MarkerEvent) -> None:
        with self._lock:
            if event.sample_index < self._cursor:
                raise ValueError("late marker")
            heapq.heappush(self._pending, event)

    def drain(self, start: int, end: int) -> tuple[MarkerEvent, ...]:
        with self._lock:
            if start < self._cursor or end < start:
                raise ValueError("invalid interval")
            events = []
            while self._pending and self._pending[0].sample_index < end:
                event = heapq.heappop(self._pending)
                if event.sample_index >= start:
                    events.append(event)
            self._cursor = end
            return tuple(events)
