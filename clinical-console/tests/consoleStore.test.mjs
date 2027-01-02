import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const config = JSON.parse(readFileSync(new URL('../../eeg-bridge/configs/mi_fes_default.json', import.meta.url)));
const bootstrap = {
  config, gestures: [],
  patients: [{ patient_id: 'P1', default_gesture: 'hand_open', affected_side: 'left' }],
  state: {
    snapshot_seq: 1, running: true, paused: true, patient_id: 'P1', session_id: 'S1',
    elapsed: 1, mi: { confidence: .6, valid: true }, safety: { latched: false },
    eeg: { end: 2, samples: [[1], [2]] },
    plan: { ...config, gesture_id: 'full_grasp', fes: config.gestures.full_grasp },
  },
};

for (const desktop of [false, true]) {
  test((desktop ? 'Tauri' : 'Browser') + ' ignores stale commands and disconnected streams', async t => {
    const endpoint = desktop ? 'http://127.0.0.1:45678' : 'http://127.0.0.1:45679';
    let stream;
    const commands = [];
    globalThis.isTauri = desktop;
    globalThis.window = {
      location: { origin: desktop ? 'tauri://localhost' : endpoint }, setTimeout,
      __TAURI_INTERNALS__: { invoke: async command => {
        assert.equal(command, 'get_bridge_endpoint');
        return { url: endpoint, running: true, pid: 42 };
      } },
    };
    globalThis.EventSource = class {
      constructor(url) { this.url = url; stream = this; }
      send(state) { this.onmessage({ data: JSON.stringify(state) }); }
      close() { this.closed = true; }
    };
    t.mock.method(globalThis, 'fetch', async (url, options) => {
      if (url.endsWith('/bootstrap')) return Response.json(bootstrap);
      if (url.includes('/history?')) return Response.json([]);
      if (url.endsWith('/calibration/status')) return Response.json({ saved: false, stats: null });
      return new Promise(resolve => commands.push({ url, signal: options.signal, reply: value => resolve(Response.json(value)) }));
    });

    const store = await import('../src/services/consoleStore.ts?desktop=' + desktop);
    t.after(store.disconnect);
    assert.equal(store.sampleTime(15_000, 250), '01:00.0');
    assert.equal(store.sampleTime(15_025, 250), '01:00.1');
    await store.connect();
    assert.equal(stream.url, endpoint + '/api/stream');
    stream.send({ ...bootstrap.state, snapshot_seq: 2 });
    assert.deepEqual(store.samples.value, [[1], [2]]);
    assert.equal(store.canRestart.value, false);

    const resume = store.control('resume');
    const emergency = store.control('estop');
    const stopped = { ...bootstrap.state, snapshot_seq: 4, running: false, paused: false, safety: { latched: true } };
    assert.equal(commands[1].url, endpoint + '/api/estop');
    commands[1].reply(stopped);
    await emergency;
    assert.equal(store.busy.value, true);
    commands[0].reply({ ...bootstrap.state, snapshot_seq: 3, paused: false });
    await resume;
    stream.send(bootstrap.state);
    assert.equal(store.busy.value, false);
    assert.equal(store.live.value.safety.latched, true);

    stream.send({ ...stopped, snapshot_seq: 5, safety: { latched: false } });
    assert.equal(store.canStart.value, true);
    store.plan.trials = '';
    await store.control('start');
    assert.equal(commands.length, 2);
    const oldStream = stream;
    const calibration = store.calibrate('run');
    const outstandingStop = store.control('estop');
    oldStream.onmessage({ data: 'invalid' });
    assert.equal(store.online.value, false);
    assert.equal(oldStream.closed, true);
    assert.equal(commands[2].signal.aborted, true);
    assert.equal(commands[3].signal.aborted, false);
    await store.connect();
    stream.send({ ...bootstrap.state, snapshot_seq: 2 });
    oldStream.send(stopped);
    commands[2].reply({ stats: { cv: .84 } });
    commands[3].reply(stopped);
    await Promise.all([calibration, outstandingStop]);
    assert.equal(store.live.value.snapshot_seq, 2);
    assert.equal(store.calibration.value.stats, null);
    assert.equal(store.error.value, '');
  });
}

test('EEG history deduplicates overlap, marks missing rows and survives reconnects on the same clock', async t => {
  globalThis.isTauri = false;
  globalThis.window = { location: { origin: 'http://localhost' }, setTimeout };
  const state = (seq, end, values, session_id = 'S1') => ({
    ...bootstrap.state, snapshot_seq: seq, session_id,
    eeg: { end, samples: values.map(value => [value]) },
  });
  let initial = state(1, 100, [99, 100]);
  let stream;
  globalThis.EventSource = class {
    constructor() { stream = this; }
    send(s) { this.onmessage({ data: JSON.stringify(s) }); }
    close() {}
  };
  t.mock.method(globalThis, 'fetch', async url => {
    if (url.endsWith('/bootstrap')) return Response.json({ ...bootstrap, state: initial });
    if (url.includes('/history?')) return Response.json([]);
    return Response.json({ saved: false, stats: null });
  });
  const store = await import('../src/services/consoleStore.ts?eeg');
  t.after(store.disconnect);
  await store.connect();
  stream.send(state(2, 102, [100, 101, 102]));
  stream.send(state(3, 106, [105, 106]));
  const visible = [[99], [100], [101], [102], [], [], [105], [106]];
  assert.deepEqual(store.samples.value, visible);
  stream.onerror();
  assert.deepEqual(store.samples.value, visible);
  initial = state(5, 109, [109]);
  await store.connect();
  stream.send(state(6, 109, [109]));
  assert.deepEqual(store.samples.value, [...visible, [], [], [109]]);
  stream.send(state(7, 200_000, [0]));
  assert.equal(store.samples.value.length, Math.ceil(4.25 * config.fs));
  assert.deepEqual(store.samples.value.slice(-2), [[], [0]]);
  stream.send(state(8, 2, [1, 2]));
  assert.deepEqual(store.samples.value, [[1], [2]]);
  stream.send(state(9, 3, [3], 'S2'));
  assert.deepEqual(store.samples.value, [[3]]);
  store.patientId.value = 'P2';
  assert.deepEqual(store.samples.value, []);
});

test('profile saves preserve the active prescription, while patient changes load defaults', async t => {
  globalThis.isTauri = false;
  globalThis.window = { location: { origin: 'http://localhost' }, setTimeout };
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    if (url.includes('/history?')) return Response.json([]);
    if (url.endsWith('/calibration/status')) return Response.json({ saved: false, stats: null });
    assert.ok(url.endsWith('/patients'));
    const data = JSON.parse(options.body);
    return Response.json({ ...data, patient_id: data.patient_id || 'P2' });
  });
  const store = await import('../src/services/consoleStore.ts?patients');
  t.after(store.disconnect);
  store.config.value = config;
  store.online.value = true;
  store.patients.value = [...bootstrap.patients];
  store.select(store.patients.value[0]);
  store.choose('full_grasp');
  const timing = { trials: 17, pre_seconds: 9, post_seconds: 12, protocol_arm: 'arm_c_block1_active' };
  const stimulation = { current_ma: 2.4, width_us: 214, frequency_hz: 39 };
  Object.assign(store.plan, timing);
  Object.assign(store.fes, stimulation);
  store.preview.value = false;

  for (const changes of [{ notes: 'follow-up' }, { default_gesture: 'pinch_grip', affected_side: 'right' }]) {
    assert.equal(await store.savePatient({ ...store.patient.value, ...changes }), true);
    assert.equal(store.patientId.value, 'P1');
    assert.deepEqual(store.plan, timing);
    assert.deepEqual(store.fes, stimulation);
    assert.equal(store.gestureId.value, 'full_grasp');
    assert.equal(store.preview.value, false);
  }
  assert.equal(store.patient.value.notes, 'follow-up');
  assert.equal(store.affectedSide.value, 'right');

  assert.equal(await store.savePatient({ patient_id: '', default_gesture: 'tripod_grasp' }), true);
  assert.equal(store.patientId.value, 'P2');
  assert.equal(store.gestureId.value, 'tripod_grasp');
  assert.equal(store.fes.width_us, config.gestures.tripod_grasp.width_us);
  assert.equal(await store.savePatient({ ...store.patient.value, archived: true }), true);
  assert.equal(store.patientId.value, 'P1');
  assert.equal(store.gestureId.value, 'pinch_grip');
  assert.equal(store.fes.width_us, config.gestures.pinch_grip.width_us);
});
