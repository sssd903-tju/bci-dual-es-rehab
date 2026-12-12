"""Typed settings. JSON may tighten the built-in simulation ceilings."""

from dataclasses import asdict, dataclass, fields, is_dataclass
import json
from math import isfinite
from pathlib import Path

from .types import SystemMode, Waveform

MONTAGE = ("Fz", "FCz", "C3", "Cz", "C4", "CP3", "CP4", "Pz")


@dataclass(frozen=True)
class EEGConfig:
    channels: tuple[str, ...] = MONTAGE
    fs: float = 250.0
    chunk_samples: int = 50
    max_impedance_kohm: float = 20.0

    def __post_init__(self) -> None:
        names = tuple(self.channels)
        object.__setattr__(self, "channels", names)
        if not all(isinstance(s, str) and s.strip() for s in names):
            raise ValueError("invalid channel name")
        if not set(MONTAGE).issubset(names) or len(set(names)) != len(names) or len(names) > 32:
            raise ValueError("require unique montage including all eight reference sites")
        _positive(self)
        if self.fs <= 100 or self.chunk_samples > self.fs:
            raise ValueError("invalid Nyquist frequency or chunk size")


def _positive(settings: object) -> None:
    if not is_dataclass(settings):
        raise ValueError("expected dataclass")
    for field in fields(settings):
        value = getattr(settings, field.name)
        if field.type in (int, float):
            if type(value) not in (int, float) or not isfinite(value) or value <= 0:
                raise ValueError(f"invalid {field.name}")
            if field.type is int and type(value) is not int:
                raise ValueError(f"{field.name} must be an integer")


@dataclass(frozen=True)
class MIConfig:
    channel: int = 1
    current_ma: float = 5.0
    pulse_width_us: int = 250
    frequency_hz: int = 30
    duration_s: float = 1.0
    ramp_s: float = 0.2
    refractory_s: float = 2.0
    confidence_threshold: float = 0.7
    min_consecutive_hits: int = 3
    hand: str = "right"


@dataclass(frozen=True)
class TEASConfig:
    channel: int = 2
    current_ma: float = 2.0
    pulse_width_us: int = 200
    duration_s: float = 1.0
    ramp_s: float = 0.2
    baseline_s: float = 5.0
    step_ma: float = 0.5
    waveform: Waveform = Waveform.CONTINUOUS_LOW_2HZ
    discomfort_threshold: float = 0.7


@dataclass(frozen=True)
class Limits:
    max_current_ma: float
    max_pulse_width_us: int
    max_frequency_hz: int
    max_charge_uc: float
    max_duration_s: float
    max_step_ma: float
    min_ramp_s: float = 0.1
    max_ramp_s: float = 2.0


FES_CAP = Limits(25.0, 400, 50, 10.0, 5.0, 5.0)
TEAS_CAP = Limits(15.0, 300, 100, 5.0, 10.0, 2.0)


@dataclass(frozen=True)
class SystemConfig:
    eeg: EEGConfig = EEGConfig()
    mi: MIConfig = MIConfig()
    teas: TEASConfig = TEASConfig()
    fes_limits: Limits = FES_CAP
    teas_limits: Limits = TEAS_CAP
    watchdog_timeout_s: float = 1.0

    def limits(self, mode: SystemMode) -> Limits:
        return self.fes_limits if mode is SystemMode.MI_FES else self.teas_limits

    def __post_init__(self) -> None:
        _positive(self)
        for cfg, limits, cap in (
            (self.mi, self.fes_limits, FES_CAP),
            (self.teas, self.teas_limits, TEAS_CAP),
        ):
            _positive(cfg)
            _positive(limits)
            if any(getattr(limits, k) > v for k, v in asdict(cap).items() if k.startswith("max")):
                raise ValueError("cannot relax hard limits")
            if not cap.min_ramp_s <= limits.min_ramp_s <= cfg.ramp_s <= limits.max_ramp_s:
                raise ValueError("invalid ramp")
            if not 2 * cfg.ramp_s <= cfg.duration_s <= limits.max_duration_s:
                raise ValueError("invalid train duration")
            for value in (cfg.current_ma, cfg.ramp_s, cfg.duration_s):
                if round(value * 1000) / 1000 != value:
                    raise ValueError("train parameters require milliunit precision")
            if cfg.channel > 255 or cfg.current_ma > min(limits.max_current_ma, limits.max_step_ma):
                raise ValueError("invalid channel or initial current")
            if (
                cfg.pulse_width_us > limits.max_pulse_width_us
                or cfg.current_ma * cfg.pulse_width_us > 1000 * limits.max_charge_uc
            ):
                raise ValueError("invalid pulse width or charge")
        if self.mi.hand not in ("left", "right") or self.mi.confidence_threshold > 1:
            raise ValueError("invalid MI settings")
        if self.mi.frequency_hz > self.fes_limits.max_frequency_hz:
            raise ValueError("invalid FES frequency")
        if (
            self.teas.baseline_s < 2
            or self.teas.discomfort_threshold > 1
            or self.teas.step_ma > self.teas_limits.max_step_ma
            or not isinstance(self.teas.waveform, Waveform)
            or self.teas.waveform is Waveform.BIPHASIC_FES
        ):
            raise ValueError("invalid TEAS settings")
        if teas_frequency(self.teas.waveform) > self.teas_limits.max_frequency_hz:
            raise ValueError("TEAS waveform exceeds frequency limit")
        if round(self.teas.step_ma * 500) / 500 != self.teas.step_ma:
            raise ValueError("TEAS half step requires milliunit precision")
        if self.eeg.chunk_samples / self.eeg.fs >= self.watchdog_timeout_s:
            raise ValueError("chunk interval must be shorter than watchdog timeout")


def load_config(path: str | Path | None = None) -> SystemConfig:
    """Load a complete or partial JSON configuration, rejecting unknown keys."""
    if path is None:
        return SystemConfig()
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("expected configuration object")
    try:
        for key, cls in (
            ("eeg", EEGConfig),
            ("mi", MIConfig),
            ("teas", TEASConfig),
            ("fes_limits", Limits),
            ("teas_limits", Limits),
        ):
            if key in raw:
                values = {**asdict(getattr(SystemConfig(), key)), **raw[key]}
                if key == "teas":
                    values["waveform"] = Waveform(values["waveform"])
                raw[key] = cls(**values)
        return SystemConfig(**raw)
    except TypeError as exc:
        raise ValueError(f"invalid configuration: {exc}") from exc


def teas_frequency(waveform: Waveform) -> int:
    """Peak pulse rate, including the fast segment of dense-disperse."""
    return (
        100 if waveform in (Waveform.CONTINUOUS_HIGH_100HZ, Waveform.DENSE_DISPERSE_2_100HZ) else 2
    )
