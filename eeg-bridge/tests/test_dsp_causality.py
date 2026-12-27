import unittest
import struct
import numpy as np
from eeg_bridge.brainflow import (
    Packet,
    UltraMicroEEG,
    EEGPacketError,
    SyntheticMIEEG,
    RingBuffer,
)
from eeg_bridge.dsp import CausalDSP, window, good_window
from eeg_bridge.stimulator import crc16


class TestDSP(unittest.TestCase):
    def setUp(self):
        self.p = SyntheticMIEEG().recv(1200)
        self.p.pulses[[22, 102, 599, 600]] = True
        self.p.data[103] = np.nan

    def part(self, start, end):
        p = self.p
        return Packet(start, p.data[start:end], p.impedance, p.bad, p.pulses[start:end])

    def test_prefix_and_chunk_invariance(self):
        full = CausalDSP().process(self.p)
        dsp = CausalDSP()
        cuts = [0, 1, 23, 103, 210, 600, 615, 1200]
        joined = window([dsp.process(self.part(i, j)) for i, j in zip(cuts, cuts[1:])])
        diff = max(
            np.max(np.abs(a - b))
            for a, b in zip(
                [full.clean, *full.bands.values()],
                [joined.clean, *joined.bands.values()],
            )
        )
        self.assertLess(diff, 1e-10)
        np.testing.assert_array_equal(full.valid, joined.valid)
        self.assertTrue(joined.blank[23])
        print("max_abs_diff =", diff)

    def test_future_leakage(self):
        before = CausalDSP().process(self.p)
        self.p.data[600:] *= 120
        self.p.pulses[600:] = True
        after = CausalDSP().process(self.p)
        leak = max(
            np.max(np.abs(before.bands[k][:600] - after.bands[k][:600]))
            for k in before.bands
        )
        self.assertEqual(leak, 0.0)
        np.testing.assert_array_equal(before.clean[:600], after.clean[:600])
        np.testing.assert_array_equal(before.valid[:600], after.valid[:600])
        print("future_leakage =", leak)

    def test_notch_and_band_selectivity(self):
        p = SyntheticMIEEG().recv(2000)
        t = np.arange(2000) / 250
        p.data[:] = np.sin(2 * np.pi * t[:, None] * [6, 10, 20, 37, 50, 6, 10, 20])
        out = CausalDSP().process(p)
        self.assertLess(np.std(out.clean[-500:, 4]), 1e-6)
        for i, band in enumerate(("theta", "mu", "beta", "emg")):
            self.assertGreater(np.std(out.bands[band][-500:, i]), 0.6)

    def test_blank_spike_and_dropout(self):
        block = CausalDSP().process(self.p)
        self.assertFalse(good_window(block))
        self.assertTrue(np.isfinite(block.clean).all())
        p = SyntheticMIEEG().recv(250)
        p.bad[5] = True
        self.assertFalse(good_window(CausalDSP().process(p)))

    def test_incomplete_mask_cannot_poison_persistent_filters(self):
        dsp = CausalDSP()
        bad = self.part(0, 110)
        bad.pulses = bad.pulses[:100]
        with self.assertRaises(ValueError):
            dsp.process(bad)
        clean = dsp.process(self.p).clean
        np.testing.assert_array_equal(clean, CausalDSP().process(self.p).clean)


class TestPackets(unittest.TestCase):
    def frame(self, start=0):
        z = [1, 2, 3, 4, -1, np.nan, 45, 5]
        data = (
            struct.pack("<2sBBHQI", b"UM", 1, 8, 3, start, 2)
            + np.array(z + list(range(24)), dtype="<f4").tobytes()
        )
        return data + struct.pack("<H", crc16(data))

    def test_stream_fragments_ring_and_gap(self):
        source = UltraMicroEEG()
        ring = RingBuffer(4)
        raw = self.frame()
        source.feed(raw[:-1])
        with self.assertRaises(BlockingIOError):
            source.recv()
        source.feed(raw[-1:] + self.frame(3))
        p = source.recv(1)
        self.assertEqual(
            p.bad.tolist(), [False, True, False, False, True, True, True, False]
        )
        self.assertEqual(p.data.shape, (3, 8))
        ring.append(p)
        ring.append(source.recv())
        np.testing.assert_array_equal(ring.last(4)[:, 0], [16, 0, 8, 16])
        with self.assertRaises(ValueError):
            ring.append(p)

    def test_invalid_packet(self):
        for raw in [
            self.frame()[:-1] + bytes([self.frame()[-1] ^ 1]),
            b"NO" + self.frame()[2:],
        ]:
            a = UltraMicroEEG()
            a.feed(raw)
            with self.assertRaises(EEGPacketError):
                a.recv()

    def test_ring_accepts_unsigned_clock_and_rejects_broadcasting(self):
        source = UltraMicroEEG()
        source.feed(self.frame(2**63) + self.frame(2**63 + 3))
        ring = RingBuffer(4)
        ring.append(source.recv())
        packet = source.recv()
        original = packet.data
        packet.data = original[:, :1]
        with self.assertRaises(ValueError):
            ring.append(packet)
        packet.data = original
        ring.append(packet)
        np.testing.assert_array_equal(ring.last(4)[:, 0], [16, 0, 8, 16])
