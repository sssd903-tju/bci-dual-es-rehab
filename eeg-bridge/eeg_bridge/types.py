from dataclasses import dataclass
from enum import StrEnum
from typing import Literal, TypedDict

Side = Literal["left", "right"]


class GestureId(StrEnum):
    OPEN = "hand_open"
    GRASP = "full_grasp"
    PINCH = "pinch_grip"
    WRIST = "wrist_extension"
    TRIPOD = "tripod_grasp"


class ProtocolArm(StrEnum):
    A = "arm_a_active"
    C = "arm_c_block1_active"


class BlockPhase(StrEnum):
    IDLE = "idle"
    PRE = "pre_resting"
    REST = "rest"
    CUE = "cue"
    IMAGERY = "imagery"
    FEEDBACK = "feedback"
    ITI = "iti"
    POST = "post_resting"
    COMPLETE = "complete"
    ABORTED = "aborted"


@dataclass(frozen=True)
class FESCommand:
    channel: int = 1
    current_ma: float = 5
    width_us: int = 250
    frequency_hz: int = 30
    duration_ms: int = 1000
    ramp_up_ms: int = 200
    ramp_down_ms: int = 200

    @property
    def current_ua(self) -> int:
        return round(self.current_ma * 1000)

    @property
    def charge_uc(self) -> float:
        return self.current_ua * self.width_us / 1_000_000


@dataclass(frozen=True)
class SafetyStatus:
    latched: bool
    authorized: bool
    active: bool
    fault: str


@dataclass(frozen=True)
class IntentResult:
    confidence: float = 0.0
    erd_db: float = 0.0
    dwell: int = 0
    ready: bool = False
    valid: bool = False


@dataclass(frozen=True)
class EEG0Baseline:
    bandpowers: dict[str, dict[str, float]]
    bsi: float
    quality: float
    samples: int


class Metrics(TypedDict):
    trials_total: int
    trials_triggered: int
    trigger_rate: float
    mean_erd_db: float
    mean_confidence: float
    fatigue_slope: float
    emg_tension_ratio: float
    trains_delivered: int


class Delta(TypedDict):
    contralateral_mu_change_db: float
    bilateral_symmetry_delta: float
    emg_change_ratio: float


class Hint(TypedDict):
    central_drive_level: Literal["low", "moderate", "high"]
    emg_tension_alert: bool
    suggested_next_strategy: Literal[
        "facilitate_dense_disperse", "relax_conservative", "rest_first"
    ]
    note: str


@dataclass(frozen=True)
class EEG1Handoff:
    patient_id: str
    session_id: str
    protocol_arm: ProtocolArm
    gesture_id: GestureId
    affected_side: Side
    eeg0_summary: EEG0Baseline
    eeg1_summary: EEG0Baseline
    mi_fes_metrics: Metrics
    delta_eeg1_minus_eeg0: Delta
    downstream_teas_hint: Hint
    schema_version: Literal["eeg1_handoff.v1"] = "eeg1_handoff.v1"
