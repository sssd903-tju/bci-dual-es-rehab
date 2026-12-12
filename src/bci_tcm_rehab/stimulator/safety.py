"""Serialize all output decisions with heartbeat expiry and the stop latch."""

from collections.abc import Callable
from math import isfinite
from threading import Event, RLock, Thread
from time import monotonic

from ..config import SystemConfig, teas_frequency
from ..types import SafetyStatus, StimCommand, SystemMode, Waveform
from .driver import MockStimulatorTransport, StimulatorDriver
from .protocol import MessageType, ProtocolError, encode_command


class SafetyError(RuntimeError):
    """Output denied by the interlock."""


class SafetyInterlock:
    def __init__(
        self,
        driver: StimulatorDriver,
        config: SystemConfig = SystemConfig(),
        *,
        simulation_clock: Callable[[], float] | None = None,
    ) -> None:
        if simulation_clock is not None and not isinstance(
            driver.transport, MockStimulatorTransport
        ):
            raise ValueError("virtual time is restricted to mock transports")
        self.driver = driver
        self.config = config
        self._clock = simulation_clock or monotonic
        self._lock = RLock()
        self._beat: float | None = None
        self._last: StimCommand | None = None
        self._until = 0.0
        self._latched = False
        self._reason = "awaiting heartbeat"
        self._closed = Event()
        self._monitor: Thread | None = None
        if simulation_clock is None:
            self._monitor = Thread(target=self._watch, daemon=True)
            self._monitor.start()

    def _watch(self) -> None:
        while not self._closed.wait(min(0.02, self.config.watchdog_timeout_s / 10)):
            try:
                self.check_watchdog()
            except (OSError, ProtocolError):
                # A failed stop is already latched by _stop.
                continue

    def _stop(self, emergency: bool = False) -> None:
        self._last = None
        self._until = 0.0
        try:
            if emergency:
                self.driver.estop()
            else:
                self.driver.stop_output()
        except Exception:
            self._latched = True
            self._reason = "stop unacknowledged"
            raise

    def _transaction(self, kind: MessageType, payload: bytes = b"") -> None:
        try:
            self.driver._send(kind, payload)
        except Exception:
            self.trigger_estop("communication fault")
            raise

    def check_watchdog(self) -> bool:
        with self._lock:
            if self._beat is None or self._closed.is_set():
                return False
            if not 0 <= self._clock() - self._beat <= self.config.watchdog_timeout_s:
                self._beat = None
                self._reason = "heartbeat expired"
                self._stop()
                return False
            return True

    def _require_ready(self) -> None:
        if self._latched or self._closed.is_set():
            raise SafetyError(self._reason or "interlock closed")

    def heartbeat(self) -> None:
        with self._lock:
            self._require_ready()
            if self._beat is not None and not self.check_watchdog():
                raise SafetyError(self._reason)
            now = self._clock()
            self._transaction(MessageType.HEARTBEAT)
            self._beat = now
            self._reason = ""
            if not self.check_watchdog():
                raise SafetyError(self._reason)

    def _validate(self, c: StimCommand) -> bytes:
        if not isinstance(c.mode, SystemMode) or not isinstance(c.waveform, Waveform):
            raise SafetyError("invalid mode or waveform")
        lim = self.config.limits(c.mode)
        values = (
            c.current_ma,
            c.pulse_width_us,
            c.frequency_hz,
            c.duration_s,
            c.ramp_up_s,
            c.ramp_down_s,
            c.channel,
        )
        if any(type(x) not in (int, float) or not isfinite(x) or x <= 0 for x in values):
            raise SafetyError("expected finite positive parameters")
        if (
            c.current_ma > lim.max_current_ma
            or c.pulse_width_us > lim.max_pulse_width_us
            or c.frequency_hz > lim.max_frequency_hz
            or c.charge_uc > lim.max_charge_uc
            or c.duration_s > lim.max_duration_s
        ):
            raise SafetyError("mode limit exceeded")
        if (
            min(c.ramp_up_s, c.ramp_down_s) < lim.min_ramp_s
            or max(c.ramp_up_s, c.ramp_down_s) > lim.max_ramp_s
            or c.ramp_up_s + c.ramp_down_s > c.duration_s + 1e-12
        ):
            raise SafetyError("invalid ramp")
        if c.mode is SystemMode.MI_FES:
            if c.waveform is not Waveform.BIPHASIC_FES:
                raise SafetyError("expected FES train")
        elif c.waveform is Waveform.BIPHASIC_FES or c.frequency_hz != teas_frequency(c.waveform):
            raise SafetyError("inconsistent TEAS waveform")
        last = self._last
        previous = (
            last.current_ma if last and (last.mode, last.channel) == (c.mode, c.channel) else 0.0
        )
        if c.current_ma - previous > lim.max_step_ma + 1e-12:
            raise SafetyError("current step exceeded")
        try:
            return encode_command(c)
        except ProtocolError as exc:
            raise SafetyError(str(exc)) from exc

    def submit(self, command: StimCommand) -> None:
        with self._lock:
            self._require_ready()
            if not self.check_watchdog():
                raise SafetyError(self._reason)
            payload = self._validate(command)
            self._transaction(MessageType.SET_OUTPUT, payload)
            self._last = command
            self._until = self._clock() + command.duration_s
            if not self.check_watchdog():
                raise SafetyError(self._reason)

    def stop_output(self) -> None:
        with self._lock:
            self._stop()

    def trigger_estop(self, reason: str) -> None:
        with self._lock:
            self._latched = True
            self._reason = reason or "emergency stop"
            self._beat = None
            self._stop(emergency=True)

    def clear_estop(self, operator_id: str) -> None:
        if not isinstance(operator_id, str) or not operator_id.strip():
            raise SafetyError("operator ID required")
        with self._lock:
            if self._closed.is_set():
                raise SafetyError("closed")
            if self._latched:
                self._stop()
                self._latched = False
                self._reason = f"cleared by {operator_id}, awaiting heartbeat"

    @property
    def status(self) -> SafetyStatus:
        with self._lock:
            ok = self.check_watchdog()
            return SafetyStatus(
                self._latched,
                ok,
                self._reason,
                self._last is not None and self._clock() < self._until,
            )

    def close(self) -> None:
        with self._lock:
            if self._closed.is_set():
                return
            self._closed.set()
            try:
                self._stop()
            finally:
                self.driver.close()
        if self._monitor:
            self._monitor.join()
