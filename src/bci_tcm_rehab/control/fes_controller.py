"""Intent-triggered, refractory-limited muscle stimulation."""

from math import isfinite

from ..config import MIConfig
from ..types import IntentResult, StimCommand, SystemMode, Waveform


class FESController:
    def __init__(self, cfg: MIConfig = MIConfig()) -> None:
        self.cfg = cfg
        self.ready_at = 0.0

    def trigger(self, intent: IntentResult, now: float) -> StimCommand | None:
        c = self.cfg
        if (
            not isfinite(now)
            or now < self.ready_at
            or not intent.confirmed
            or not c.confidence_threshold <= intent.confidence <= 1
            or intent.consecutive_hits < c.min_consecutive_hits
        ):
            return None
        self.ready_at = now + c.duration_s + c.refractory_s
        return StimCommand(
            SystemMode.MI_FES,
            c.channel,
            c.current_ma,
            c.pulse_width_us,
            c.frequency_hz,
            c.duration_s,
            c.ramp_s,
            c.ramp_s,
            Waveform.BIPHASIC_FES,
        )
