"""Immutable domain values. EEG amplitudes use microvolts and time uses seconds."""

from dataclasses import dataclass, field
from enum import StrEnum

import numpy as np
from numpy.typing import NDArray

Samples = NDArray[np.float64]


class SystemMode(StrEnum):
    MI_FES = "mi_fes"
    TEAS_DEQI = "teas_deqi"


class RehabState(StrEnum):
    IDLE = "idle"
    REST = "rest"
    CUE = "cue"
    IMAGERY = "imagery"
    FEEDBACK = "feedback"
    ITI = "iti"
    BASELINE = "baseline"
    ACUPOINT_STIM = "acupoint_stim"
    POST_TRAIN_EVAL = "post_train_eval"
    STOPPED = "stopped"
    COMPLETED = "completed"
    FAULT = "fault"
    ESTOP = "estop"


class Waveform(StrEnum):
    CONTINUOUS_LOW_2HZ = "continuous_low_2hz"
    CONTINUOUS_HIGH_100HZ = "continuous_high_100hz"
    DENSE_DISPERSE_2_100HZ = "dense_disperse_2_100hz"
    INTERMITTENT = "intermittent"
    BIPHASIC_FES = "biphasic_fes"


class DeqiState(StrEnum):
    SUB_THRESHOLD = "sub_threshold"
    APPROACHING = "approaching"
    OPTIMAL_DEQI = "optimal_deqi"
    ADAPTED_HABITUATION = "adapted_habituation"
    OVER_STIMULATED = "over_stimulated"
    POOR_SIGNAL = "poor_signal"


@dataclass(frozen=True)
class EEGChunk:
    data: Samples
    timestamps: Samples
    start_index: int
    artifact: NDArray[np.bool_] = field(default_factory=lambda: np.empty(0, bool))
    bad_channels: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        x = np.array(self.data, dtype=float, copy=True)
        t = np.array(self.timestamps, dtype=float, copy=True)
        if x.ndim != 2 or not x.size or t.shape != (x.shape[1],):
            raise ValueError("expected channels × samples with one timestamp per sample")
        if self.start_index < 0 or not np.isfinite(t).all() or np.any(np.diff(t) <= 0):
            raise ValueError("invalid sample clock")
        mask = (
            np.zeros(t.size, bool)
            if self.artifact.size == 0
            else np.array(self.artifact, dtype=bool, copy=True)
        )
        if mask.shape != t.shape:
            raise ValueError("invalid pulse mask")
        for name, array in (("data", x), ("timestamps", t), ("artifact", mask)):
            array.setflags(write=False)
            object.__setattr__(self, name, array)
        object.__setattr__(self, "bad_channels", tuple(self.bad_channels))

    @property
    def end_index(self) -> int:
        return self.start_index + self.timestamps.size


@dataclass(frozen=True, order=True)
class MarkerEvent:
    sample_index: int
    label: str


@dataclass(frozen=True)
class IntentResult:
    confidence: float
    confirmed: bool
    consecutive_hits: int
    method: str


@dataclass(frozen=True)
class DeqiAssessment:
    state: DeqiState
    deqi_index: float
    theta_engagement: float
    somatosensory_mu_mod: float
    spectral_balance: float
    functional_connectivity: float
    discomfort_score: float


@dataclass(frozen=True)
class StimCommand:
    mode: SystemMode
    channel: int
    current_ma: float
    pulse_width_us: int
    frequency_hz: int
    duration_s: float
    ramp_up_s: float
    ramp_down_s: float
    waveform: Waveform
    biphasic: bool = True

    @property
    def charge_uc(self) -> float:
        return self.current_ma * self.pulse_width_us / 1000


@dataclass(frozen=True)
class SafetyStatus:
    estop: bool
    watchdog_ok: bool
    reason: str
    active: bool
