from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase
from unittest.mock import Mock, patch

import numpy as np

from bci_tcm_rehab.brainflow.amplifiers.synthetic_eeg import SyntheticEEG
from bci_tcm_rehab.brainflow.amplifiers.ultramicro_eeg import (
    EEGPacketError,
    UltraMicroEEG,
    encode_packet,
)
from bci_tcm_rehab.brainflow.marker import Marker
from bci_tcm_rehab.brainflow.metabci_bridge import MetaBCIAmplifier, MetaBCIWorker, require_metabci
from bci_tcm_rehab.brainflow.ring_buffer import RingBuffer
from bci_tcm_rehab.config import EEGConfig, MONTAGE
from bci_tcm_rehab.types import EEGChunk, MarkerEvent


class StreamingTests(TestCase):
    def test_atomic_wrap_and_clock(self) -> None:
        ring = RingBuffer(2, 17)

        def append(start: int) -> None:
            t = np.arange(start, start + 20, dtype=float)
            ring.append(EEGChunk(np.stack((t, -t)), t, start))

        def read() -> None:
            for _ in range(70):
                x = ring.latest()
                np.testing.assert_array_equal(x.data[0], x.timestamps)
                np.testing.assert_array_equal(np.diff(x.timestamps), np.ones(16))

        append(0)
        with ThreadPoolExecutor(max_workers=4) as pool:
            readers = [pool.submit(read) for _ in range(3)]
            for i in range(20, 1000, 20):
                append(i)
            for result in readers:
                result.result()
        self.assertEqual(ring.latest(4).start_index, 996)
        with self.assertRaises(ValueError):
            ring.latest().data[0, 1] = 0
        with self.assertRaises(ValueError):
            append(999)
        with self.assertRaises(ValueError):
            ring.append(EEGChunk(np.zeros((2, 2)), np.array([998, 999]), 1000))

    def test_half_open_marker_alignment(self) -> None:
        marker = Marker()
        for i in (50, 49, 0):
            marker.push(MarkerEvent(i, str(i)))
        self.assertEqual([e.sample_index for e in marker.drain(0, 50)], [0, 49])
        self.assertEqual(marker.drain(50, 51), (MarkerEvent(50, "50"),))
        with self.assertRaises(ValueError):
            marker.push(MarkerEvent(0, "late"))

    def test_amplifier_lifecycle_and_dispatch(self) -> None:
        amp = SyntheticEEG()
        sink = Mock()
        worker = MetaBCIWorker(sink, {"cue": 7})
        amp.register_worker("marker", worker)
        with self.assertRaises(RuntimeError):
            amp.recv()
        amp.start()
        amp.marker.push(MarkerEvent(14, "cue"))
        chunk = amp.recv()
        self.assertTrue(worker.running)
        self.assertEqual(amp.buffer.latest().end_index, chunk.end_index)
        self.assertEqual(sink.put.call_args.args[0][14, -1], 7)
        amp.stop()
        self.assertFalse(worker.running)
        with self.assertRaises(RuntimeError):
            amp.recv()

    def test_metabci_roundtrip_and_optional_import(self) -> None:
        rows = np.ones((4, 9))
        rows[:, -1] = [0, 3, 0, 0]
        source, sink = Mock(), Mock()
        source.recv.return_value = rows
        amp = MetaBCIAmplifier(source, EEGConfig())
        amp.register_worker("external", MetaBCIWorker(sink))
        amp.start()
        self.assertEqual(amp.recv().data[0, 0], 1e6)
        np.testing.assert_equal(sink.put.call_args.args[0], rows)
        amp.stop()
        with patch("bci_tcm_rehab.brainflow.metabci_bridge.find_spec", return_value=None):
            with self.assertRaises(ImportError):
                require_metabci()

    def test_packets_fragmentation_impedance_and_crc(self) -> None:
        for n in (8, 16, 32):
            config = EEGConfig(channels=MONTAGE + tuple(f"X{i}" for i in range(n - 8)))
            amp = UltraMicroEEG(config)
            amp.start()
            x = np.arange(n * 13, dtype=float).reshape(n, 13)
            imp = np.full(n, 5.0)
            imp[2] = 25
            raw = encode_packet(x, 0, imp, lead_off=1)
            amp.feed(raw[:-2])
            with self.assertRaises(BlockingIOError):
                amp.recv()
            amp.feed(raw[-2:] + encode_packet(x, 13, imp))
            chunk = amp.recv()
            self.assertEqual(chunk.bad_channels, ("Fz", "C3"))
            np.testing.assert_array_equal(chunk.data, x)
            self.assertEqual(amp.recv().start_index, 13)
            for bad in (b"XX" + raw[2:], raw[:-1] + bytes([raw[-1] ^ 1])):
                with self.assertRaises(EEGPacketError):
                    amp.feed(bad)
            amp.stop()

    def test_pulse_counts_independent_of_chunk_boundaries(self) -> None:
        from bci_tcm_rehab.types import StimCommand, SystemMode, Waveform

        for wave, rate, expected in (
            (Waveform.BIPHASIC_FES, 30, 30),
            (Waveform.CONTINUOUS_LOW_2HZ, 2, 2),
            (Waveform.CONTINUOUS_HIGH_100HZ, 100, 100),
            (Waveform.DENSE_DISPERSE_2_100HZ, 100, 51),
            (Waveform.INTERMITTENT, 2, 1),
        ):
            mode = SystemMode.MI_FES if wave is Waveform.BIPHASIC_FES else SystemMode.TEAS_DEQI
            amp = SyntheticEEG()
            amp.start()
            amp.stimulate(StimCommand(mode, 1, 2, 200, rate, 1, 0.2, 0.2, wave))
            mask = np.concatenate([amp.recv(37).artifact for _ in range(8)])
            self.assertEqual(mask.sum(), expected)
            self.assertFalse(mask[250:].any())
            amp.stop()
