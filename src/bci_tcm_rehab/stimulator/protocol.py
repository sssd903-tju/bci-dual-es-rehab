"""Version 1 big-endian stimulator frames and fixed-point train payloads."""

from binascii import crc_hqx
from dataclasses import dataclass
from enum import IntEnum
from math import isfinite
from struct import Struct, error as StructError

from ..types import StimCommand, SystemMode, Waveform

MAGIC = b"\xaa\x55"
HEADER = Struct(">2sBBHH")
CRC = Struct(">H")
TRAIN = Struct(">BBBHHHIII")
MODES = (SystemMode.MI_FES, SystemMode.TEAS_DEQI)
WAVES = (
    Waveform.CONTINUOUS_LOW_2HZ,
    Waveform.CONTINUOUS_HIGH_100HZ,
    Waveform.DENSE_DISPERSE_2_100HZ,
    Waveform.INTERMITTENT,
    Waveform.BIPHASIC_FES,
)


class MessageType(IntEnum):
    HEARTBEAT = 1
    PING = 1
    SET_OUTPUT = 2
    STOP_OUTPUT = 3
    ESTOP = 4
    ACK = 5
    FAULT = 6


class ProtocolError(ValueError):
    """Malformed or unexpected frame."""


class TruncatedFrame(ProtocolError):
    """Frame is incomplete."""


class CRCError(ProtocolError):
    """Integrity check failed."""


class MagicError(ProtocolError):
    """Missing sync word."""


@dataclass(frozen=True)
class Frame:
    msg_type: MessageType
    seq: int
    payload: bytes = b""


def crc16(data: bytes) -> int:
    return crc_hqx(data, 0xFFFF)


def encode_frame(msg_type: MessageType, seq: int, payload: bytes = b"") -> bytes:
    try:
        body = HEADER.pack(MAGIC, 1, MessageType(msg_type), seq, len(payload)) + payload
    except (StructError, ValueError, TypeError) as exc:
        raise ProtocolError("invalid header or payload") from exc
    return body + CRC.pack(crc16(body))


def decode_frame(data: bytes) -> Frame:
    if len(data) < HEADER.size:
        raise TruncatedFrame("incomplete header")
    magic, version, kind, seq, size = HEADER.unpack_from(data)
    if magic != MAGIC:
        raise MagicError("bad sync word")
    expected = HEADER.size + size + CRC.size
    if len(data) < expected:
        raise TruncatedFrame("missing payload or CRC")
    if len(data) != expected or version != 1:
        raise ProtocolError("trailing data or unsupported version")
    if crc16(data[:-2]) != CRC.unpack(data[-2:])[0]:
        raise CRCError("bad CRC")
    try:
        return Frame(MessageType(kind), seq, bytes(data[HEADER.size : -2]))
    except ValueError as exc:
        raise ProtocolError("unknown message type") from exc


def milliunits(value: float) -> int:
    if not isfinite(value) or round(value * 1000) / 1000 != value:
        raise ProtocolError("value must be representable in milliunits")
    return round(value * 1000)


def encode_command(c: StimCommand) -> bytes:
    if c.biphasic is not True:
        raise ProtocolError("v1 supports symmetric biphasic trains only")
    try:
        return TRAIN.pack(
            MODES.index(c.mode) + 1,
            c.channel,
            WAVES.index(c.waveform) + 1,
            milliunits(c.current_ma),
            c.pulse_width_us,
            c.frequency_hz,
            milliunits(c.duration_s),
            milliunits(c.ramp_up_s),
            milliunits(c.ramp_down_s),
        )
    except (StructError, ValueError, TypeError, OverflowError) as exc:
        raise ProtocolError("invalid train payload") from exc


def decode_command(payload: bytes) -> StimCommand:
    if len(payload) != TRAIN.size:
        raise ProtocolError("expected one train")
    mode, channel, wave, ua, pw, hz, ms, up, down = TRAIN.unpack(payload)
    if not 1 <= mode <= len(MODES) or not 1 <= wave <= len(WAVES):
        raise ProtocolError("unknown mode or waveform")
    return StimCommand(
        MODES[mode - 1],
        channel,
        ua / 1000,
        pw,
        hz,
        ms / 1000,
        up / 1000,
        down / 1000,
        WAVES[wave - 1],
    )
