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
export const live = shallowRef<State>(), online = ref(false), error = ref(''), busy = ref(false);
export const locked = computed(() => !!live.value?.running || !online.value || busy.value);
export const historyRows = ref<HistoryRow[]>([]), report = ref<EEG1Handoff>();
export const calibration = ref<Calibration>({ saved: false, stats: null });
export const trend = shallowRef<number[]>([]), samples = shallowRef<number[][]>([]);
export const preview = ref(true);
export const percent = (x: number) => Math.round(x * 100) + '%';

export function clock(seconds: number) {
  return [Math.floor(seconds / 60), Math.floor(seconds % 60)].map(x => String(x).padStart(2, '0')).join(':');
}

interface BridgeEndpoint {
  url: string;
  port: number;
  pid: number;
  running: boolean;
  error: string | null;
}

export const desktop = isTauri();
export const bridgeUrl = ref(desktop ? '' : 'http://127.0.0.1:8780');
export const bridgePid = ref<number>();
export const connectionError = ref('');
export const restarting = ref(false);

async function api<T>(path: string, data?: unknown): Promise<T> {
  if (!bridgeUrl.value) throw Error('信号桥尚未就绪');
  const r = await fetch(bridgeUrl.value + '/api/' + path, data === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data)
  });
  if (!r.ok)
    throw Error((await r.json()).error || '请求失败');
  return r.json();
}

async function guarded(fn: () => Promise<void>) {
  try {
    error.value = '';
    await fn();
  }
  catch (e) {
    error.value = e instanceof Error ? e.message : String(e);
  }
}

export function choose(id: GestureId, params = config.value?.gestures[id]) {
  gestureId.value = id;
  preview.value = true;
  if (params)
    Object.assign(fes, { current_ma: params.current_ma, width_us: params.width_us, frequency_hz: params.frequency_hz });
}

export function select(p: Patient) {
  patientId.value = p.patient_id;
  choose(p.default_gesture);
}

function selection() { return { patient_id: patientId.value, gesture_id: gestureId.value }; }

export function calibrate(action: string) {
  const key = selection();
  return guarded(async () => {
    const result = await api<Calibration>('calibration/' + action, key);
    if (key.patient_id === patientId.value && key.gesture_id === gestureId.value)
      calibration.value = result;
  });
}

export function history() {
  const id = patientId.value;
  if (id)
    return guarded(async () => {
      const rows = await api<HistoryRow[]>('history?patient_id=' + encodeURIComponent(id));
      if (id === patientId.value)
        historyRows.value = rows;
    });
}
watch([patientId, gestureId, () => patient.value?.affected_side], () => {
  calibration.value = { saved: false, stats: null };
  if (patientId.value) void calibrate('status');
});
watch(patientId, () => {
  historyRows.value = [];
  trend.value = [];
  samples.value = [];
  void history();
});

export function showReport(id: string) {
  const patient_id = patientId.value;
  return guarded(async () => {
    const result = await api<EEG1Handoff>('report?' + new URLSearchParams({ patient_id, session_id: id }));
    if (patientId.value === patient_id && !live.value?.running) report.value = result;
  });
}

export async function savePatient(data: Patient) {
  if (locked.value) return false;
  let success = false;
  busy.value = true;
  await guarded(async () => {
    const saved = await api<Patient>('patients', data);
    patients.value = [...patients.value.filter(p => p.patient_id !== saved.patient_id), saved];
    const next = saved.archived ? patients.value.find(p => !p.archived) : saved;
    if (next)
      select(next);
    else
      patientId.value = '';
    success = true;
  });
  busy.value = false;
  return success;
}

function ingest(s: State) {
  const prev = live.value;
  const fresh = prev?.session_id !== s.session_id || s.eeg.end < prev.eeg.end;
  if (fresh) {
    samples.value = [];
    trend.value = [];
  }
  if (s.running && s.plan && (fresh || !prev?.running)) {
    report.value = undefined;
    const p = s.plan;
    patientId.value = s.patient_id;
    choose(p.gesture_id, p.fes);
    Object.assign(plan, { protocol_arm: p.protocol_arm, trials: p.trials, pre_seconds: p.pre_seconds, post_seconds: p.post_seconds });
  }
  const count = s.eeg.end - (fresh ? 0 : prev?.eeg.end ?? 0);
  if (count > s.eeg.samples.length) samples.value = [];
  if (count > 0) {
    samples.value = samples.value.concat(s.eeg.samples.slice(-count)).slice(-1000);
  }
  if (s.running && !s.paused && s.elapsed !== prev?.elapsed) {
    const ticks = fresh ? 1 : Math.max(0, Math.min(150, s.elapsed - (prev?.elapsed ?? 0)));
    trend.value = [...trend.value, ...Array(ticks).fill(s.mi.confidence)].slice(-150);
  }
  if (prev?.running && !s.running) {
    history();
    preview.value = false;
  }
  live.value = s;
}

export async function control(action: string, operator_id = '') {
  if (busy.value && action !== 'estop') return;
  const path = action.includes('estop') ? action : 'session/' + action;
  busy.value = true;
  await guarded(async () => ingest(await api<State>(path, action === 'start' ? { ...selection(), ...plan, fes } : { operator_id })));
  busy.value = false;
}

let source: EventSource | undefined;
let retry: number | undefined;
let generation = 0;
let attempts = 0;

export function disconnect() {
  generation++;
  clearTimeout(retry);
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
      if (first)
        select(first);
    }
    ingest(data.state);
    if (reconnecting && patientId.value) {
      calibrate('status');
      history();
    }
    const stream = new EventSource(bridgeUrl.value + '/api/stream');
    source = stream;
    stream.onmessage = e => {
      if (current !== generation) return;
      attempts = 0;
      connectionError.value = '';
      online.value = true;
      ingest(JSON.parse(e.data));
    };
    stream.onerror = () => {
      if (current !== generation) return;
      disconnect();
      connectionError.value = '信号流已断开，正在重新连接…';
      retry = window.setTimeout(connect, 500);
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
  if (!desktop || restarting.value || busy.value || (online.value && (live.value?.running || live.value?.safety.latched))) return;
  disconnect();
  restarting.value = true;
  connectionError.value = '';
  bridgeUrl.value = '';
  bridgePid.value = undefined;
  attempts = 0;
  await guarded(async () => { await invoke<BridgeEndpoint>('restart_bridge'); });
  restarting.value = false;
  await connect();
}

export function openRecordingsDir() {
  return guarded(() => invoke<void>('open_recordings_dir'));
}
