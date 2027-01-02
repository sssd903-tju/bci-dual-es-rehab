import type { Fes } from '../types/protocol';

// The store's rolling FIFO is indexed in bridge samples. Keep a fractional
// playhead on that clock, including between consecutive 100 ms snapshots.
interface Playout {
  end: number;
  at: number;
  start: number;
  rate: number;
  limit: number;
}

export function sampleAt(clock: Playout, now: number) {
  return Math.min(clock.limit, clock.start + Math.max(0, now - clock.at) * clock.rate);
}

export function playout(end: number, hz: number, now: number, previous?: Playout): Playout {
  const target = end - 0.14 * hz;
  const cursor = previous && end > previous.end ? sampleAt(previous, now) : target;
  // Slew through ordinary jitter without moving any already drawn sample
  // abruptly. Re-anchor after a long outage or a sample-clock restart.
  const mismatch = (target - cursor) / hz;
  const reset = Math.abs(mismatch) > 0.2 || cursor > end;
  const correction = reset ? 0 : Math.max(-0.06, Math.min(0.06, mismatch));
  return {
    end, at: now, start: reset ? target : cursor, rate: hz * (1 + correction) / 1000,
    // Show a short dashed tail on starvation, then hold the last traces.
    limit: end + 0.2 * hz,
  };
}

// Both SVG plots use milliseconds horizontally and milliamps vertically.
export function biphasicTrace(pulse: Fes) {
  const period = 1000 / pulse.frequency_hz;
  const width = pulse.width_us / 1000;
  const amplitude = pulse.current_ma;
  if (!(width > 0 && period >= 2 * width && Number.isFinite(period))) return;
  const pair = (start: number) =>
    ` H${start} V${-amplitude} h${width} V${amplitude} h${width} V0`;
  let train = 'M0 0';
  // Start inside the plot so the leading edge is visible at every frequency.
  for (let t = 5; t < 120; t += period) train += pair(t);
  return {
    train: train + ' H120',
    detail: 'M0 0' + pair(0.5 - width) + ' H1',
    period,
    charge: amplitude * width,
  };
}
