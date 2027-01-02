import { ref, computed, reactive, shallowRef, watch } from 'vue';
import { invoke, isTauri } from '@tauri-apps/api/core';
import type { Patient, Config, State, Gesture, GestureId, Arm, Fes, Calibration, HistoryRow, EEG1Handoff, Phase } from '../types/protocol';
export const phaseName: Record<Phase, string> = { idle: '待机', pre_resting: '基线采集', rest: '静息', cue: '动作提示', imagery: '运动想象', feedback: '动作反馈', iti: '试次间隔', post_resting: '提取 EEG1', complete: '已完成', aborted: '已终止' };
export const config = shallowRef<Config>();
export const patients = ref<Patient[]>([]), gestures = ref<Gesture[]>([]);
export const patientId = ref(''), gestureId = ref<GestureId>('hand_open');
export const patient = computed(() => patients.value.find(p => p.patient_id === patientId.value));
export const gesture = computed(() => gestures.value.find(g => g.id === gestureId.value));
export const plan = reactive({ protocol_arm: 'arm_a_active' as Arm, trials: 3, pre_seconds: 4, post_seconds: 4 });
export const fes = reactive<Fes>({ current_ma: 5, width_us: 250, frequency_hz: 30 });
export const charge = computed(() => fes.current_ma * fes.width_us / 1000);
export const live = shallowRef<State>(), online = ref(false), error = ref('');
export const affectedSide = computed(() => live.value?.running
  ? live.value.plan?.affected_side : patient.value?.affected_side);
const pending = ref(0);
export const busy = computed(() => pending.value > 0);
export const locked = computed(() => !!live.value?.running || !online.value || busy.value);
// Vue's number modifier yields an empty string while the user clears a field.
const inRange = (v: number, max: number) => Number.isInteger(v) && v >= 1 && v <= max;
export const validTiming = computed(() => inRange(plan.trials, 100) &&
  inRange(plan.pre_seconds, 180) && inRange(plan.post_seconds, 180));
export const validFes = computed(() => {
  const limits = config.value?.safety;
  return !!limits && Number.isFinite(fes.current_ma) && fes.current_ma > 0 &&
    Math.round(fes.current_ma * 1000) / 1000 === fes.current_ma &&
    fes.current_ma <= Math.min(limits.step_ma, limits.current_ma) &&
    inRange(fes.width_us, limits.width_us) && inRange(fes.frequency_hz, limits.frequency_hz) &&
    charge.value <= limits.charge_uc;
});
export const canStart = computed(() => !locked.value && !!patient.value && !patient.value.archived &&
  !live.value?.safety.latched && validTiming.value && validFes.value);
export const historyRows = ref<HistoryRow[]>([]), report = ref<EEG1Handoff>();
export const calibration = ref<Calibration>({ saved: false, stats: null });
export const trend = shallowRef<(number | null)[]>([]), samples = shallowRef<number[][]>([]);
export const preview = ref(true);
export const percent = (x: number) => Math.round(x * 100) + '%';

export function clock(seconds: number) {
  return [Math.floor(seconds / 60), Math.floor(seconds % 60)].map(x => String(x).padStart(2, '0')).join(':');
}

export function sampleTime(sample: number, fs: number) {
  const tenths = Math.floor(sample * 10 / fs);
  return clock(tenths / 10) + '.' + (tenths % 10);
}

interface BridgeEndpoint {
  url: string;
  port: number;
  pid: number;
  running: boolean;
  error: string | null;
}

export const desktop = isTauri();
// The standalone server serves the console on its own port. Vite proxies /api.
export const bridgeUrl = ref(desktop ? '' : window.location.origin);
export const bridgePid = ref<number>();
export const connectionError = ref('');
export const restarting = ref(false);
export const canRestart = computed(() => desktop && !restarting.value && !busy.value &&
  (!bridgePid.value || !(live.value?.running || live.value?.safety.latched)));

let source: EventSource | undefined;
let retry: number | undefined;
let streamTimeout: number | undefined;
let generation = 0;
let attempts = 0;
let lastSnapshot = -1;
const requests = new Set<AbortController>();

async function api<T>(path: string, data?: unknown): Promise<T> {
  if (!bridgeUrl.value) throw Error('信号桥尚未就绪');
  const current = generation;
  const request = new AbortController();
  // Let a stop already in flight finish even if the stream disconnects. Its
  // response still belongs to the old connection and must not replace live data.
  if (path !== 'estop' && path !== 'session/stop') requests.add(request);
  const timeout = window.setTimeout(() => request.abort(), 10_000);
  try {
    const options: RequestInit = { signal: request.signal };
    if (data !== undefined) {
      options.method = 'POST';
      options.headers = { 'Content-Type': 'application/json' };
      options.body = JSON.stringify(data);
    }
    const r = await fetch(bridgeUrl.value + '/api/' + path, options);
    const result = await r.json();
    if (!r.ok) throw Error(result.error || '请求失败');
    if (current !== generation || request.signal.aborted) throw Error('信号桥连接已失效');
    return result;
  } catch (e) {
    if (request.signal.aborted) throw Error('信号桥请求超时，请核对当前状态');
    throw e;
  } finally {
    clearTimeout(timeout);
    requests.delete(request);
  }
}

async function guarded(fn: () => Promise<void>, background = false) {
  const current = generation;
  try {
    if (!background) error.value = '';
    await fn();
  } catch (e) {
    if (current === generation) error.value = e instanceof Error ? e.message : String(e);
  }
}

// E-stop may overlap an ordinary mutation. Keep controls locked until both settle.
async function mutate(fn: () => Promise<void>) {
  pending.value++;
  try {
    await guarded(fn);
  } finally {
    pending.value--;
  }
}

export function choose(id: GestureId, params = config.value?.gestures[id]) {
  gestureId.value = id;
  preview.value = true;
  if (params)
    Object.assign(fes, { current_ma: params.current_ma, width_us: params.width_us, frequency_hz: params.frequency_hz });
}

export function select(p: Patient) {
  // Profile edits update the record in place. Only a patient change should
  // load defaults over the operator's current prescription and preview.
  if (p.patient_id === patientId.value) return;
  patientId.value = p.patient_id;
  choose(p.default_gesture);
}

function selection() { return { patient_id: patientId.value, gesture_id: gestureId.value }; }

let calibrationRequest = 0, historyRequest = 0, reportRequest = 0;

export function calibrate(action: 'status' | 'run' | 'load' | 'save' | 'reset') {
  if (action !== 'status' && locked.value) return;
  const key = selection();
  const side = patient.value?.affected_side;
  const request = ++calibrationRequest;
  const update = async () => {
    const result = await api<Calibration>('calibration/' + action, key);
    if (request === calibrationRequest && side === patient.value?.affected_side &&
        key.patient_id === patientId.value && key.gesture_id === gestureId.value)
      calibration.value = result;
  };
  return action === 'status' ? guarded(update, true) : mutate(update);
}

export function history() {
  const id = patientId.value;
  const request = ++historyRequest;
  if (id && bridgeUrl.value)
    return guarded(async () => {
      const rows = await api<HistoryRow[]>('history?patient_id=' + encodeURIComponent(id));
      if (request === historyRequest && id === patientId.value)
        historyRows.value = rows;
    }, true);
}
watch([patientId, gestureId, () => patient.value?.affected_side], () => {
  calibration.value = { saved: false, stats: null };
  if (patientId.value) void calibrate('status');
});
watch(patientId, () => {
  reportRequest++;
  report.value = undefined;
  historyRows.value = [];
  void history();
});
watch(patientId, () => {
  trend.value = [];
  samples.value = [];
}, { flush: 'sync' });

export function showReport(id: string) {
  if (locked.value) return;
  const patient_id = patientId.value;
  const request = ++reportRequest;
  return guarded(async () => {
    const result = await api<EEG1Handoff>('report?' + new URLSearchParams({ patient_id, session_id: id }));
    if (request !== reportRequest || patientId.value !== patient_id || live.value?.running) return;
    if (result.patient_id !== patient_id || result.session_id !== id || result.schema_version !== 'eeg1_handoff.v1')
      throw Error('报告与所选档案、会话或交接版本不匹配');
    report.value = result;
  });
}

export async function savePatient(data: Patient) {
  if (locked.value) return false;
  let success = false;
  await mutate(async () => {
    const saved = await api<Patient>('patients', data);
    const index = patients.value.findIndex(p => p.patient_id === saved.patient_id);
    if (index < 0) patients.value.push(saved);
    else patients.value[index] = saved;
    if (!live.value?.running) {
      const next = saved.archived ? patients.value.find(p => !p.archived) : saved;
      if (next) select(next);
      else patientId.value = '';
    }
    success = true;
  });
  return success;
}

// SSE snapshots overlap by up to 100 rows. Keep a little more than four seconds
// so the scope can play behind the newest packet without losing its left edge.
function appendSamples(eeg: State['eeg'], count: number) {
  if (count <= 0) return;
  const capacity = Math.ceil(4.25 * config.value!.fs);
  const rows = eeg.samples.slice(-Math.min(count, capacity));
  // An empty row is missing time, distinct from an actual zero on every lead.
  // Only mark gaps between observations, never before the first observation.
  const missing = samples.value.length ? Math.min(count, capacity) - rows.length : 0;
  const gaps = Array.from({ length: missing }, (): number[] => []);
  samples.value = samples.value.concat(gaps, rows).slice(-capacity);
}

function ingest(s: State) {
  if (!Number.isSafeInteger(s?.snapshot_seq) || typeof s.running !== 'boolean' ||
      !s.safety || !s.mi || !Array.isArray(s.eeg?.samples) ||
      !Number.isSafeInteger(s.eeg.end) || s.eeg.end < 0) throw Error('信号桥状态无效');
  // REST and SSE can arrive out of order, even during a pause at the same EEG index.
  if (s.snapshot_seq <= lastSnapshot) return;
  const prev = live.value;
  // A new transport can resume the same acquisition. Only reset the sample
  // clock for a new recording, a different patient or a source rewind.
  const fresh = !prev || prev.session_id !== s.session_id ||
    prev.patient_id !== s.patient_id || s.eeg.end < prev.eeg.end;
  if (fresh) {
    samples.value = [];
    trend.value = [];
  }
  if (s.running && s.plan && (fresh || !prev?.running)) {
    reportRequest++;
    report.value = undefined;
    const p = s.plan;
    patientId.value = s.patient_id;
    choose(p.gesture_id, p.fes);
    Object.assign(plan, { protocol_arm: p.protocol_arm, trials: p.trials, pre_seconds: p.pre_seconds, post_seconds: p.post_seconds });
  }
  appendSamples(s.eeg, s.eeg.end - (fresh ? 0 : prev.eeg.end));
  if (s.running && (fresh || s.elapsed !== prev?.elapsed)) {
    const missed = fresh ? 0 : Math.max(0, Math.min(149, s.elapsed - (prev?.elapsed ?? 0) - 1));
    trend.value = [...trend.value, ...Array(missed).fill(null), s.mi.valid ? s.mi.confidence : null].slice(-150);
  }
  if (prev?.running && !s.running) {
    void history();
    preview.value = false;
  }
  live.value = s;
  lastSnapshot = s.snapshot_seq;
}

export async function control(action: 'start' | 'pause' | 'resume' | 'stop' | 'estop' | 'clear-estop', operator_id = '') {
  if (!online.value || (busy.value && action !== 'estop')) return;
  if (action === 'start' && !canStart.value) return;
  const path = action.includes('estop') ? action : 'session/' + action;
  await mutate(async () => ingest(await api<State>(path, action === 'start' ? { ...selection(), ...plan, fes } : { operator_id })));
}

export function disconnect() {
  generation++;
  lastSnapshot = -1;
  for (const request of requests) request.abort();
  clearTimeout(retry);
  clearTimeout(streamTimeout);
  source?.close();
  source = undefined;
  online.value = false;
}

export async function connect() {
  disconnect();
  const current = generation;
  try {
    // Always resolve the desktop endpoint again after a disconnect. Restart
    // assigns a new port, and a standalone bridge may own the browser port.
    if (desktop) {
      const endpoint = await invoke<BridgeEndpoint>('get_bridge_endpoint');
      if (current !== generation) return;
      if (!endpoint.running || !endpoint.url) {
        bridgePid.value = undefined;
        bridgeUrl.value = '';
        if (endpoint.error) throw Error(endpoint.error);
        // A first launch may be awaiting the macOS project folder prompt.
        // Only offer a manual restart once the supervisor reports a failure.
        connectionError.value = '';
        retry = window.setTimeout(connect, attempts++ < 6 ? 300 : 1200);
        return;
      }
      bridgeUrl.value = endpoint.url;
      bridgePid.value = endpoint.pid;
    }
    const data = await api<{
      patients: Patient[];
      gestures: Gesture[];
      config: Config;
      state: State;
    }>('bootstrap');
    if (current !== generation) return;
    const reconnecting = !!live.value;
    config.value = data.config;
    patients.value = data.patients;
    gestures.value = data.gestures;
    if (!live.value) {
      const { trials, pre_seconds, post_seconds } = data.config;
      Object.assign(plan, { trials, pre_seconds, post_seconds });
    }
    if (!patient.value || patient.value.archived) {
      const first = data.patients.find(p => !p.archived);
      if (first) select(first);
      else patientId.value = '';
    }
    ingest(data.state);
    if (reconnecting && patientId.value) {
      void calibrate('status');
      void history();
    }
    const stream = new EventSource(bridgeUrl.value + '/api/stream');
    source = stream;
    function lost() {
      if (current !== generation) return;
      disconnect();
      connectionError.value = '信号流已断开，正在重新连接…';
      retry = window.setTimeout(connect, 500);
    }
    // A stalled TCP connection can stay open without delivering an error event.
    streamTimeout = window.setTimeout(lost, 5000);
    stream.onerror = lost;
    stream.onmessage = e => {
      if (current !== generation) return;
      try {
        ingest(JSON.parse(e.data));
      } catch {
        lost();
        return;
      }
      clearTimeout(streamTimeout);
      streamTimeout = window.setTimeout(lost, 5000);
      attempts = 0;
      connectionError.value = '';
      online.value = true;
    };
  } catch (e) {
    if (current !== generation) return;
    connectionError.value = desktop
      ? (e instanceof Error ? e.message : String(e))
      : '请启动「启动信号解码桥.command」，正在重新连接…';
    retry = window.setTimeout(connect, attempts++ < 6 ? 300 : 1800);
  }
}

export async function restartBridge() {
  if (!canRestart.value) return;
  disconnect();
  const current = generation;
  restarting.value = true;
  connectionError.value = '';
  bridgeUrl.value = '';
  bridgePid.value = undefined;
  attempts = 0;
  await guarded(async () => { await invoke<BridgeEndpoint>('restart_bridge'); });
  restarting.value = false;
  if (current === generation) await connect();
}

export function openRecordingsDir() {
  return guarded(() => invoke<void>('open_recordings_dir'));
}
