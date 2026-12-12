# Phase 1 hardware interface contract

This document defines the v1 bench interfaces implemented in this repository. Packet layouts and timing choices beyond the Phase 1 requirements are proposals pending firmware agreement. The native demos use synthetic EEG and mock ACKs. No physical device is required.

Both streams use CRC16-CCITT-FALSE with polynomial 0x1021, initial value 0xFFFF, no reflection and no final XOR. Compute over every byte from the first magic byte through the last payload byte. ASCII `123456789` gives 0x29B1. The two protocols store the checksum in their respective byte orders.

## UltraMicro EEG input

Little-endian, packed without padding. The host and source must agree on montage order and sample rate out of band. The default is Fz, FCz, C3, Cz, C4, CP3, CP4, Pz at 250 Hz.

| Offset | Type | Meaning |
| --- | --- | --- |
| 0 | 2 bytes | ASCII UM, hex 55 4D |
| 2 | u8 | Version 1 |
| 3 | u8 | C channels, equal to configured montage size, up to 32 |
| 4 | u16 | N samples per channel, 1 through 4096 |
| 6 | u64 | Absolute zero-based first sample index |
| 14 | u32 | Lead-off mask, bit 0 is first channel, unused high bits zero |
| 18 | C × f32 | Impedance in kΩ, channel order |
| 18 + 4C | N × C × f32 | Sample-major voltage in µV, IEEE 754 |
| 18 + 4C(1+N) | u16 | CRC |

The header format is `<2sBBHQI`. Total size is 20 + 4C(1+N) bytes. Sample i has timestamp (first + i)/fs in seconds. Each successive packet starts at the previous exclusive end. Nonfinite, negative or above-limit impedance (default 20 kΩ), or a set lead bit marks the corresponding channel bad. Bad channels remain in the array and invalidate worker decisions. Pulse masks are host-side metadata. This EEG frame has no trigger column.

`UltraMicroEEG.feed` accepts fragmented or concatenated packets. `recv` returns one complete packet, regardless of requested chunk size, and raises `BlockingIOError` if incomplete. Invalid headers or checksums raise `EEGPacketError`. Sample clock gaps raise `ValueError` at the ring. End acquisition on corruption or discontinuity and reinitialize before resuming. Align phase boundaries with packet boundaries for native window workers.

## Dual-mode stimulator

115200 baud, 8 data bits, no parity, 1 stop bit, no flow control. Default read and write timeouts are 0.2 s per call. All fields are unsigned, packed, big-endian. One outstanding request is permitted.

| Offset | Type | Meaning |
| --- | --- | --- |
| 0 | 2 bytes | AA 55 |
| 2 | u8 | Version 1 |
| 3 | u8 | Message type |
| 4 | u16 | Sequence, first request 1, increments modulo 65536 |
| 6 | u16 | L payload bytes, excludes CRC |
| 8 | L bytes | Payload |
| 8 + L | u16 | CRC |

Header format is `>2sBBHH`. Total length is 10 + L. A decoder accepts exactly one frame. Bad magic, truncation and checksum errors raise `MagicError`, `TruncatedFrame` and `CRCError`, all subclasses of `ProtocolError`. Unknown types, unsupported versions and extra bytes also fail.

| Type | Name | Payload and behavior |
| --- | --- | --- |
| 01 | PING / HEARTBEAT | Empty, renew heartbeat |
| 02 | SET_OUTPUT | Exactly one 21-byte train, replaces the previous setpoint |
| 03 | STOP_OUTPUT | Empty, terminate all output |
| 04 | ESTOP | Empty, terminate all output immediately |
| 05 | ACK | Empty, echoes the request sequence |
| 06 | FAULT | 0–256 opaque diagnostic bytes, echoes the request sequence |

The host accepts only an empty matching ACK. An unexpected response, timeout, truncated reply or FAULT during heartbeat or train submission latches the interlock and attempts ESTOP. A failed stop remains latched and raises an error. No automatic command retry is performed. Keep independent firmware timeouts and physical disconnects available for bench tests.

### SET_OUTPUT payload

Offsets are relative to the payload. The struct is `>BBBHHHIII`. All numeric train parameters must be positive and exactly representable in the wire units.

| Offset | Type | Meaning |
| --- | --- | --- |
| 0 | u8 | Mode 1 MI_FES, 2 TEAS_DEQI |
| 1 | u8 | One-based output channel |
| 2 | u8 | Waveform code below |
| 3 | u16 | Peak current in µA |
| 5 | u16 | Width of each phase in µs |
| 7 | u16 | Peak pulse repetition rate in Hz |
| 9 | u32 | Total train duration in ms including ramps |
| 13 | u32 | Ramp-up duration in ms |
| 17 | u32 | Ramp-down duration in ms |

Each pulse is a symmetric biphasic pair with equal current magnitude and phase width, positive then negative, zero net commanded charge. The train envelope rises linearly from zero and returns linearly to zero. The device must end output at the train deadline without another host message. There is no monophasic flag.

| Code | Mode | Repetition pattern from train onset |
| --- | --- | --- |
| 1 | TEAS | Continuous 2 Hz |
| 2 | TEAS | Continuous 100 Hz |
| 3 | TEAS | 疏密波, alternate 0.5 s at 2 Hz and 0.5 s at 100 Hz, encoded peak 100 |
| 4 | TEAS | 断续波, 0.5 s at 2 Hz then 0.5 s off, encoded peak 2 |
| 5 | MI_FES | Continuous at requested FES rate |

### Interlock policy

| Limit | MI_FES | TEAS_DEQI |
| --- | ---: | ---: |
| Current (mA) | 25 | 15 |
| Width per phase (µs) | 400 | 300 |
| Peak frequency (Hz) | 50 | 100 |
| Charge per phase (µC) | 10 | 5 |
| Train duration (s) | 5 | 10 |
| Maximum upward setpoint step (mA) | 5 | 2 |
| Range of each ramp (s) | 0.1–2 | 0.1–2 |

Charge per phase equals current in mA times width in µs divided by 1000. The sum of ramps cannot exceed train duration. Configuration may tighten these bounds. Violations are rejected before transmission. Upward steps compare against the last acknowledged setpoint on the same mode and channel. Startup, stop or channel/mode changes use zero as the reference. Downward attenuation is unrestricted within the absolute envelope.

A fresh acknowledged heartbeat is mandatory. Age beyond the configured timeout (default 1 s) invalidates authorization and sends STOP_OUTPUT. The real-time monitor polls every 20 ms or one tenth of the timeout, whichever is shorter. The mock sample clock checks at transaction and telemetry boundaries. The host latches ESTOP before dispatch. Only `clear_estop(operator_id)` with a nonblank identity and an acknowledged stop clears the host latch. A new heartbeat is required. The protocol defines no remote hardware latch reset.

### Test vectors

Heartbeat with sequence 1, then the default FES train with sequence 2, including CRC, in hexadecimal.

```text
aa 55 01 01 00 01 00 00 6d 5a
aa 55 01 02 00 02 00 15 01 01 05 13 88 00 fa 00 1e 00 00 03 e8 00 00 00 c8 00 00 00 c8 b1 75
```
