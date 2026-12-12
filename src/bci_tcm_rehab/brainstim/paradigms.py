"""Sample-indexed trial state machines. Never straddle a phase boundary."""

from dataclasses import dataclass

from ..config import SystemConfig
from ..types import RehabState as State


@dataclass(frozen=True)
class Phase:
    state: State
    samples: int


class Paradigm:
    def __init__(
        self, fs: float, phases: tuple[tuple[State, float], ...], repeat_from: int = 0
    ) -> None:
        self.phases = tuple(Phase(s, round(t * fs)) for s, t in phases)
        self.repeat_from = repeat_from
        self.index = 0
        self.trial = 1
        self.elapsed = 0

    @property
    def state(self) -> State:
        return self.phases[self.index].state

    @property
    def remaining(self) -> int:
        return self.phases[self.index].samples - self.elapsed

    def advance(self, n: int) -> bool:
        """Return True on transition to a new phase."""
        if not 0 < n <= self.remaining:
            raise ValueError("invalid phase increment")
        self.elapsed += n
        if self.remaining:
            return False
        self.elapsed = 0
        self.index += 1
        if self.index == len(self.phases):
            self.index = self.repeat_from
            self.trial += 1
        return True


class MIFESParadigm(Paradigm):
    def __init__(self, cfg: SystemConfig) -> None:
        super().__init__(
            cfg.eeg.fs,
            (
                (State.REST, 2),
                (State.CUE, 0.6),
                (State.IMAGERY, 2),
                (State.FEEDBACK, cfg.mi.duration_s),
                (State.ITI, 0.6),
            ),
        )


class TEASDeqiParadigm(Paradigm):
    def __init__(self, cfg: SystemConfig) -> None:
        super().__init__(
            cfg.eeg.fs,
            (
                (State.BASELINE, cfg.teas.baseline_s),
                (State.ACUPOINT_STIM, cfg.teas.duration_s),
                (State.POST_TRAIN_EVAL, 1.6),
                (State.REST, 0.4),
            ),
            repeat_from=1,
        )
