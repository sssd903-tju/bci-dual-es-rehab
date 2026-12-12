"""Adjust the next train only after a completed post-train assessment."""

from math import floor

from ..config import SystemConfig, teas_frequency
from ..types import DeqiAssessment, DeqiState, StimCommand, SystemMode, Waveform


class AcupointController:
    def __init__(self, config: SystemConfig = SystemConfig()) -> None:
        self.cfg = config.teas
        limits = config.teas_limits
        self.ceiling = min(
            limits.max_current_ma, limits.max_charge_uc * 1000 / self.cfg.pulse_width_us
        )
        self.max_frequency = limits.max_frequency_hz
        self.current_ma = self.cfg.current_ma
        self.waveform = self.cfg.waveform
        self.protective_hold = False
        self.paused = False

    def command(self) -> StimCommand | None:
        if self.paused:
            return None
        c = self.cfg
        return StimCommand(
            SystemMode.TEAS_DEQI,
            c.channel,
            self.current_ma,
            c.pulse_width_us,
            teas_frequency(self.waveform),
            c.duration_s,
            c.ramp_s,
            c.ramp_s,
            self.waveform,
        )

    def adjust(self, assessment: DeqiAssessment) -> None:
        state = assessment.state
        self.paused = state is DeqiState.POOR_SIGNAL
        if self.paused:
            return
        if (
            state is DeqiState.OVER_STIMULATED
            or assessment.discomfort_score >= self.cfg.discomfort_threshold
        ):
            self.current_ma = max(0.001, floor(self.current_ma * 750) / 1000)
            self.protective_hold = True
        elif self.protective_hold:
            self.protective_hold = False
        elif state is DeqiState.ADAPTED_HABITUATION:
            dense = Waveform.DENSE_DISPERSE_2_100HZ
            self.waveform = (
                dense
                if self.max_frequency >= 100 and self.waveform is not dense
                else Waveform.INTERMITTENT
            )
        elif state in (DeqiState.SUB_THRESHOLD, DeqiState.APPROACHING):
            step = self.cfg.step_ma * (0.5 if state is DeqiState.APPROACHING else 1)
            self.current_ma = min(
                round(self.current_ma + step, 3), floor(self.ceiling * 1000) / 1000
            )
