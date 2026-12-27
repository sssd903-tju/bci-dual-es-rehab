import unittest
from dataclasses import replace
from io import BytesIO
from eeg_bridge.stimulator import (
    SafetyInterlock,
    SerialDriver,
    MockDriver,
    crc16,
    encode_frame,
    decode_frame,
    Message,
    ProtocolError,
    TruncatedFrame,
    MagicError,
    CRCError,
    pack_train,
)
from eeg_bridge.config import Limits
from eeg_bridge.types import FESCommand


class TestStim(unittest.TestCase):
    def setUp(self):
        self.t = 0
        self.d = MockDriver()
        self.s = SafetyInterlock(self.d, clock=lambda: self.t)
        self.c = FESCommand()

    def test_vectors(self):
        self.assertEqual(crc16(b"123456789"), 0x29B1)
        self.assertEqual(encode_frame(1, 1).hex(), "aa550101000100006d5a")
        frame = encode_frame(2, 2, pack_train(self.c))
        self.assertEqual(
            frame.hex(),
            "aa55010200020015010105138800fa001e000003e8000000c8000000c8b175",
        )
        self.assertEqual(decode_frame(frame), (Message.SET_OUTPUT, 2, frame[8:-2]))

    def test_frame_errors(self):
        f = encode_frame(1, 1)
        for case, exc in [
            (f[:-1], TruncatedFrame),
            (b"xx" + f[2:], MagicError),
            (f + b"x", ProtocolError),
            (f[:-1] + b"!", CRCError),
        ]:
            with self.assertRaises(exc):
                decode_frame(case)
        for kind, data in [(2, b"a"), (5, b"a"), (6, b"a" * 257), (7, b"")]:
            with self.assertRaises(ProtocolError):
                encode_frame(kind, 1, data)
        for seq in (True, -1, 65536, 1.5):
            with self.assertRaises(ProtocolError):
                encode_frame(Message.ACK, seq)

    def test_bounds_and_step(self):
        with self.assertRaises(RuntimeError):
            self.s.submit(self.c)
        self.s.heartbeat()
        for values in [
            dict(current_ma=5.001),
            dict(width_us=401),
            dict(frequency_hz=51),
            dict(duration_ms=5001),
            dict(ramp_up_ms=99),
            dict(duration_ms=399),
            dict(channel=0),
            dict(current_ma=0.0001),
            dict(current_ma=float("nan")),
        ]:
            with self.assertRaises(ValueError):
                self.s.submit(replace(self.c, **values))
        self.assertEqual(len(self.d.requests), 1)
        for x in range(5, 26, 5):
            self.s.submit(FESCommand(current_ma=x, width_us=400, frequency_hz=50))
        self.assertEqual(self.s.last.charge_uc, 10)
        with self.assertRaises(ValueError):
            self.s.submit(FESCommand(current_ma=25.001))
        with self.assertRaises(ValueError):
            Limits(charge_uc=9).validate(self.s.last, 25)
        with self.assertRaises(ValueError):
            Limits(current_ma=26)
        with self.assertRaises(ValueError):
            self.s.submit(FESCommand(channel=2, current_ma=10))
        self.s.stop()
        self.s.heartbeat()
        with self.assertRaises(ValueError):
            self.s.submit(FESCommand(current_ma=10))

    def test_watchdog_and_latch(self):
        self.s.heartbeat()
        self.s.submit(self.c)
        self.assertTrue(self.s.status().active)
        self.t = 1.01
        self.assertFalse(self.s.status().authorized)
        self.assertEqual(self.d.requests[-1][0], Message.STOP_OUTPUT)
        self.s.estop()
        with self.assertRaises(RuntimeError):
            self.s.heartbeat()
        with self.assertRaises(ValueError):
            self.s.clear_estop("  ")
        self.s.clear_estop("tester")
        with self.assertRaises(RuntimeError):
            self.s.submit(self.c)

    def test_step_boundary_uses_exact_wire_units(self):
        self.s.heartbeat()
        self.s.submit(FESCommand(current_ma=0.238))
        with self.assertRaises(ValueError):
            self.s.submit(FESCommand(current_ma=5.239))
        self.s.submit(FESCommand(current_ma=5.238))
        self.assertEqual(self.s.last.current_ua, 5238)

    def test_bad_ack_estop_and_failed_clear(self):
        for resp in (encode_frame(5, 7), encode_frame(6, 1, b"fault"), b""):
            requests = []

            def broken(frame):
                requests.append(decode_frame(frame)[0])
                return resp

            self.d.exchange = broken
            s = SafetyInterlock(self.d)
            with self.assertRaises(ProtocolError):
                s.heartbeat()
            self.assertTrue(s.latched)
            self.assertEqual(requests, [Message.HEARTBEAT, Message.ESTOP])
            with self.assertRaises(ProtocolError):
                s.clear_estop("operator")
            self.assertTrue(s.latched)

    def test_serial_in_memory(self):
        class Port(BytesIO):
            def write(self, frame):
                self.sent = frame
                return len(frame)

        port = Port(encode_frame(5, 1) + encode_frame(5, 2))
        s = SafetyInterlock(SerialDriver(port))
        s.heartbeat()
        self.assertEqual(decode_frame(port.sent)[0], 1)
        s.close()
        s.close()
        self.assertTrue(port.closed)

    def test_unlatched_clear_does_not_stop_active_train(self):
        self.s.heartbeat()
        self.s.submit(self.c)
        with self.assertRaises(RuntimeError):
            self.s.clear_estop("tester")
        self.assertTrue(self.s.status().active)

    def test_failed_emergency_ack_preserves_original_error(self):
        def broken(frame):
            if decode_frame(frame)[0] == Message.ESTOP:
                raise TimeoutError("emergency timeout")
            raise ProtocolError("mismatched ACK")

        self.d.exchange = broken
        with self.assertRaisesRegex(ProtocolError, "mismatched ACK"):
            self.s.heartbeat()
        self.assertTrue(self.s.latched)
        self.assertIn("emergency timeout", self.s.fault)

    def test_sequence_wrap_and_fault_on_train(self):
        self.s.seq = 65535
        self.s.heartbeat()
        self.assertEqual(self.d.requests[-1][1], 0)
        sent = []

        def respond(frame):
            kind, seq, _ = decode_frame(frame)
            sent.append(kind)
            if kind == Message.SET_OUTPUT:
                raise TimeoutError
            return encode_frame(Message.ACK, seq)

        self.d.exchange = respond
        with self.assertRaises(TimeoutError):
            self.s.submit(self.c)
        self.assertEqual(sent, [Message.SET_OUTPUT, Message.ESTOP])
        self.assertTrue(self.s.status().latched)
        self.s.clear_estop("op")
        self.assertFalse(self.s.status().authorized)
