import assert from 'node:assert/strict';
import test from 'node:test';
import { biphasicTrace, playout, sampleAt } from '../src/services/scopes.ts';

test('10 Hz EEG snapshots advance the playhead at 250 Hz on both 60 and 120 Hz displays', () => {
  for (const fps of [60, 120]) {
    let clock = playout(1000, 250, 0);
    assert.equal(clock.start, 965); // 140 ms behind the acquisition clock
    for (let frame = 1; frame <= fps; frame++) {
      const now = frame * 1000 / fps;
      if (frame % (fps / 10) === 0) clock = playout(1000 + now / 4, 250, now, clock);
      assert.ok(Math.abs(sampleAt(clock, now) - (965 + now / 4)) < 1e-8);
    }
  }
});

test('EEG playout absorbs jitter, holds history through starvation and resyncs after a clock reset', () => {
  const first = playout(1000, 250, 0);
  const delayed = playout(1025, 250, 130, first);
  assert.equal(sampleAt(first, 130), sampleAt(delayed, 130));
  const early = playout(1050, 250, 190, delayed);
  assert.equal(sampleAt(delayed, 190), sampleAt(early, 190));
  assert.equal(sampleAt(early, 60_000), 1050 + 50); // a bounded, dashed tail
  const recovered = playout(1500, 250, 2000, early);
  assert.equal(recovered.start, 1465);
  assert.equal(playout(25, 250, 2100, recovered).start, -10);
});

test('FES train spacing and the symmetric 1 ms detail use physical time and current units', () => {
  const pulse = { frequency_hz: 25, width_us: 250, current_ma: 5 };
  const slow = biphasicTrace(pulse);
  const fast = biphasicTrace({ ...pulse, frequency_hz: 50 });
  const edges = trace => [...trace.train.matchAll(/ H([\d.]+) V-/g)].map(match => Number(match[1]));
  assert.deepEqual(edges(slow), [5, 45, 85]);
  assert.deepEqual(edges(fast), [5, 25, 45, 65, 85, 105]);
  assert.equal(slow.detail, fast.detail);
  assert.equal(slow.charge, 1.25);
  assert.match(slow.detail, /V-5 h0\.25 V5 h0\.25 V0/);
  const narrow = biphasicTrace({ ...pulse, width_us: 100, current_ma: 2 });
  assert.match(narrow.detail, /V-2 h0\.1 V2 h0\.1 V0/);
  assert.equal(narrow.charge, 0.2);
  assert.equal(biphasicTrace({ ...pulse, frequency_hz: 0 }), undefined);
});
