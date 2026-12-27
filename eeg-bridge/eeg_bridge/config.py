import json
from pathlib import Path
from dataclasses import dataclass, asdict
from .types import FESCommand
from .gestures import GESTURES

MONTAGE = ("Fz", "FCz", "C3", "Cz", "C4", "CP3", "CP4", "Pz")
DEFAULT = Path(__file__).resolve().parents[1] / "configs/mi_fes_default.json"


def number(x, lo, hi, integer=False):
    if type(x) not in ((int,) if integer else (int, float)) or not lo <= x <= hi:
        raise ValueError(f"数值超出范围 {lo}–{hi}")
    return x


@dataclass(frozen=True)
class Limits:
    current_ma: float = 25
    width_us: int = 400
    frequency_hz: int = 50
    charge_uc: float = 10
    duration_ms: int = 5000
    step_ma: float = 5
    watchdog_s: float = 1

    def __post_init__(self):
        for key, val in asdict(self).items():
            number(
                val,
                0.001,
                getattr(type(self), key),
                key in ("width_us", "frequency_hz", "duration_ms"),
            )

    def validate(self, c: FESCommand, previous=0):
        number(c.channel, 1, 5, True)
        number(c.current_ma, 0.001, self.current_ma)
        number(previous, 0, self.current_ma)
        previous_ua = round(previous * 1000)
        if c.current_ua / 1000 != c.current_ma or previous_ua / 1000 != previous:
            raise ValueError("电流须精确到 μA")
        # Compare the exact wire-unit difference to avoid rounding at the limit.
        if (c.current_ua - previous_ua) / 1000 > self.step_ma:
            raise ValueError("超过电流上调步长")
        number(c.width_us, 1, self.width_us, True)
        number(c.frequency_hz, 1, self.frequency_hz, True)
        number(c.charge_uc, 0, self.charge_uc)
        number(c.duration_ms, 200, self.duration_ms, True)
        for ramp in (c.ramp_up_ms, c.ramp_down_ms):
            number(ramp, 100, 2000, True)
        if c.ramp_down_ms + c.ramp_up_ms > c.duration_ms:
            raise ValueError("斜坡时长超过刺激串时长")


@dataclass(frozen=True)
class Config:
    fs: int
    channels: tuple[str, ...]
    trials: int
    pre_seconds: int
    post_seconds: int
    tau_mi: float
    dwell: int
    refractory_seconds: float
    impedance_kohm: float
    safety: Limits
    gestures: dict[str, FESCommand]

    def __post_init__(self):
        if (
            self.channels != MONTAGE
            or self.fs != 250
            or set(self.gestures) != set(GESTURES)
        ):
            raise ValueError("导联、采样率或动作表错误")
        for seconds in (self.pre_seconds, self.post_seconds):
            number(seconds, 1, 180, True)
        number(self.safety.watchdog_s, 0.2, 1)
        number(self.trials, 1, 100, True)
        number(self.tau_mi, 0.01, 1)
        number(self.dwell, 1, 11, True)
        number(self.refractory_seconds, 2, 3600)
        number(self.impedance_kohm, 0.1, 20)
        for key, cmd in self.gestures.items():
            self.safety.validate(cmd)
            if cmd.channel != GESTURES[key].channel or cmd.duration_ms != 1000:
                raise ValueError("动作通道或反馈时长不匹配")


def load_config(path=DEFAULT) -> Config:
    data = json.loads(Path(path).read_text(encoding="utf8"))
    data["channels"] = tuple(data["channels"])
    data["safety"] = Limits(**data["safety"])
    data["gestures"] = {k: FESCommand(**v) for k, v in data["gestures"].items()}
    return Config(**data)
