from typing import Protocol
from ..types import EEG1Handoff


class RehabModePlugin(Protocol):
    name: str

    def prepare(self, checkpoint: EEG1Handoff) -> dict: ...
