from dataclasses import replace
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

from bci_tcm_rehab.config import FES_CAP, SystemConfig
from bci_tcm_rehab.stimulator.driver import (
    MockStimulatorTransport,
    SerialStimulatorTransport,
    StimulatorDriver,
)
from bci_tcm_rehab.stimulator.protocol import (
    CRCError,
    MagicError,
    MessageType as Msg,
    ProtocolError,
    TruncatedFrame,
    crc16,
    decode_command,
    decode_frame,
    encode_command,
    encode_frame,
)
from bci_tcm_rehab.stimulator.safety import SafetyError, SafetyInterlock
from bci_tcm_rehab.types import StimCommand, SystemMode, Waveform

FES = StimCommand(SystemMode.MI_FES, 1, 5, 250, 30, 1, 0.2, 0.2, Waveform.BIPHASIC_FES)
TEAS = StimCommand(SystemMode.TEAS_DEQI, 2, 2, 200, 2, 1, 0.2, 0.2, Waveform.CONTINUOUS_LOW_2HZ)


class ProtocolTests(TestCase):
    def test_crc_vector_and_roundtrip(self) -> None:
        self.assertEqual(crc16(b"123456789"), 0x29B1)
        for command in (FES, TEAS):
            data = encode_frame(Msg.SET_OUTPUT, 0x1234, encode_command(command))
            self.assertEqual(data[:8], bytes.fromhex("aa55010212340015"))
            frame = decode_frame(data)
            self.assertEqual(frame.seq, 0x1234)
            self.assertEqual(decode_command(frame.payload), command)

    def test_bad_packets(self) -> None:
        valid = encode_frame(Msg.FAULT, 1, b"error")
        for i in range(len(valid)):
            with self.assertRaises(TruncatedFrame):
                decode_frame(valid[:i])
        with self.assertRaises(CRCError):
            decode_frame(valid[:-3] + b"!" + valid[-2:])
        with self.assertRaises(MagicError):
            decode_frame(b"X" + valid[1:])
        with self.assertRaises(ProtocolError):
            decode_frame(valid + b"0")
        with self.assertRaises(ProtocolError):
            decode_command(b"")

    def test_serial_in_memory(self) -> None:
        serial = Mock()
        port = serial.Serial.return_value
        port.write.side_effect = len
        ack = encode_frame(Msg.ACK, 1)
        port.read.side_effect = [ack[:8], ack[8:], b""]
        with patch.dict("sys.modules", {"serial": serial}):
            driver = StimulatorDriver(SerialStimulatorTransport("mock"))
            driver.stop_output()
            with self.assertRaises(TimeoutError):
                driver.stop_output()
            driver.close()
        port.close.assert_called_once()


class SafetyTests(TestCase):
    def setUp(self) -> None:
        self.transport = MockStimulatorTransport()
        self.clock = 0.0
        self.guard = SafetyInterlock(
            StimulatorDriver(self.transport), simulation_clock=lambda: self.clock
        )
        self.addCleanup(self.guard.close)

    def last_type(self) -> Msg:
        return decode_frame(self.transport.frames[-1]).msg_type

    def test_both_envelopes_and_waveforms(self) -> None:
        self.guard.heartbeat()
        for command in (FES, TEAS):
            lim = self.guard.config.limits(command.mode)
            invalid = (
                replace(command, current_ma=lim.max_current_ma + 1),
                replace(command, current_ma=float("nan")),
                replace(command, current_ma=0.0001),
                replace(command, channel=0),
                replace(command, pulse_width_us=lim.max_pulse_width_us + 1),
                replace(command, frequency_hz=lim.max_frequency_hz + 1),
                replace(command, duration_s=lim.max_duration_s + 1),
                replace(command, ramp_up_s=0.05),
                replace(command, ramp_down_s=3),
                replace(command, ramp_down_s=0.9),
                replace(command, biphasic=False),
                replace(command, waveform=Waveform.DENSE_DISPERSE_2_100HZ),
            )
            for candidate in invalid:
                with self.subTest(command=candidate), self.assertRaises(SafetyError):
                    self.guard.submit(candidate)
        self.assertEqual(len(self.transport.frames), 1)

    def test_step_from_zero_channel_change_and_attenuation(self) -> None:
        self.guard.heartbeat()
        with self.assertRaises(SafetyError):
            self.guard.submit(replace(FES, current_ma=6))
        for current in range(5, 26, 5):
            self.guard.submit(replace(FES, current_ma=current, pulse_width_us=400))
        self.assertEqual(
            decode_command(decode_frame(self.transport.frames[-1]).payload).charge_uc, 10
        )
        with self.assertRaises(SafetyError):
            self.guard.submit(replace(FES, current_ma=25, channel=2))
        self.guard.submit(FES)
        self.guard.stop_output()
        with self.assertRaises(SafetyError):
            self.guard.submit(replace(FES, current_ma=10))

    def test_charge_independent_of_current_and_pw(self) -> None:
        cfg = SystemConfig(fes_limits=replace(FES_CAP, max_charge_uc=1.25))
        guard = SafetyInterlock(StimulatorDriver(), cfg, simulation_clock=lambda: 0)
        self.addCleanup(guard.close)
        guard.heartbeat()
        guard.submit(FES)
        with self.assertRaises(SafetyError):
            guard.submit(replace(FES, pulse_width_us=251))

    def test_watchdog_and_late_heartbeat(self) -> None:
        with self.assertRaises(SafetyError):
            self.guard.submit(FES)
        self.guard.heartbeat()
        self.guard.submit(FES)
        self.clock = 1.01
        with self.assertRaises(SafetyError):
            self.guard.heartbeat()
        self.assertEqual(self.last_type(), Msg.STOP_OUTPUT)
        self.assertFalse(self.guard.status.watchdog_ok)
        with self.assertRaises(SafetyError):
            self.guard.submit(TEAS)

    def test_autonomous_watchdog(self) -> None:
        stopped = Event()

        class Observed(MockStimulatorTransport):
            def exchange(self, request: bytes) -> bytes:
                reply = super().exchange(request)
                if decode_frame(request).msg_type is Msg.STOP_OUTPUT:
                    stopped.set()
                return reply

        guard = SafetyInterlock(StimulatorDriver(Observed()), SystemConfig(watchdog_timeout_s=0.25))
        self.addCleanup(guard.close)
        guard.heartbeat()
        guard.submit(FES)
        self.assertTrue(stopped.wait(2))
        self.assertFalse(guard.status.active)

    def test_latched_until_operator_and_fresh_heartbeat(self) -> None:
        self.guard.heartbeat()
        self.guard.submit(TEAS)
        self.guard.trigger_estop("manual")
        self.assertEqual(self.last_type(), Msg.ESTOP)
        for command in (TEAS, FES):
            with self.assertRaises(SafetyError):
                self.guard.submit(command)
        with self.assertRaises(SafetyError):
            self.guard.clear_estop("  ")
        self.assertTrue(self.guard.status.estop)
        self.guard.clear_estop("operator-7")
        with self.assertRaises(SafetyError):
            self.guard.submit(FES)
        self.guard.heartbeat()
        self.guard.submit(FES)
        self.assertTrue(self.guard.status.active)

    def test_fault_or_stale_ack_trips_latch(self) -> None:
        for reply in (encode_frame(Msg.ACK, 0), encode_frame(Msg.FAULT, 1)):
            with patch.object(
                self.transport, "exchange", side_effect=[reply, encode_frame(Msg.ACK, 2)]
            ):
                with self.assertRaises(ProtocolError):
                    self.guard.heartbeat()
            self.assertTrue(self.guard.status.estop)
            self.guard.clear_estop("operator")
