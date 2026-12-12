import { computed, ref, shallowRef } from 'vue'
import { clock, phaseNames, type PatientProfile, type SessionSummary, type Snapshot } from '../types/protocol'

export const snapshot = shallowRef<Snapshot>()
export const patients = ref<PatientProfile[]>([])
export const selected = ref('')
export const patient = computed(()=>patients.value.find(p=>p.id === selected.value))
export const historyRows = ref<SessionSummary[]>([])
export const connected = ref(false)
export const error = ref('')
export const base = ref(localStorage.getItem('bridge') || '')
export const busy = ref(false)
export const events = ref<{time:string, text:string}[]>([])
export const trend = ref<{t:number, value:number|null, second:number}[]>([])
let source: EventSource | undefined
let retryTimer: number | undefined
let generation = 0
let historyRequest = 0

async function request<T>(path:string, data?:object, method='POST'): Promise<T> {
  const res = await fetch(base.value + '/api/' + path, {
    method: data ? method : 'GET',
    headers: data ? {'Content-Type':'application/json'} : {},
    body: JSON.stringify(data), signal: AbortSignal.timeout(10000),
  })
  if (!res.headers.get('content-type')?.includes('application/json')) throw Error('桥服务未响应')
  const result = await res.json()
  if (!res.ok) throw Error(result.error || '操作失败')
  return result
}

export async function refreshPatients() {
  const gen = generation
  const {patients:list} = await request<{patients:PatientProfile[]}>('patients')
  if (gen !== generation) return
  patients.value = list
  if (!patient.value) selected.value = list.find(p=>!p.archived)?.id || list[0]?.id || ''
}
export async function refreshHistory() {
  const seq = ++historyRequest
  historyRows.value = []
  if (!selected.value) return
  try {
    const result = await request<{sessions:SessionSummary[]}>('sessions?patient_id='+encodeURIComponent(selected.value))
    if (seq === historyRequest) historyRows.value = result.sessions
  } catch (e) { if (seq === historyRequest) error.value = String(e) }
}

function accept(next:Snapshot) {
  const old = snapshot.value?.instance_id === next.instance_id ? snapshot.value : undefined
  if (old && next.revision <= old.revision) return
  const e = next.engine
  const fresh = old?.engine.session_id !== e.session_id
  if (fresh) { trend.value = []; events.value = [] }
  const log = (text:string)=>events.value.unshift({time:clock(e.elapsed_s),text})
  if (e.running) selected.value = e.patient_id
  if (fresh && e.running) log('开始训练 · '+e.patient_name)
  if (e.session_id && (fresh || old?.engine.phase !== e.phase)) log(phaseNames[e.phase])
  if (e.trains_delivered > (fresh ? 0 : old?.engine.trains_delivered || 0))
    log('模拟刺激 · 第 '+e.trains_delivered+' 组')
  const d = next.teas_deqi
  if (d.evaluations_count > (fresh ? 0 : old?.teas_deqi.evaluations_count || 0))
    log('得气指数 '+d.deqi_index.toFixed(2)+' · '+d.action)
  if (e.running && e.paused !== !!old?.engine.paused) log(e.paused?'暂停训练':'继续训练')
  if (next.hardware.estop_latched && !old?.hardware.estop_latched) log('急停 · '+next.hardware.estop_reason)
  if (!e.running && e.session_id && (fresh || old?.engine.running)) {
    log(phaseNames[e.state])
    void refreshHistory()
  }
  events.value.splice(60)
  if (e.session_id && trend.value.at(-1)?.t !== e.elapsed_s) {
    const mi = e.mode === 'mi_fes'
    trend.value.push({t:e.elapsed_s, value:mi ? next.mi_fes.confidence : d.evaluations_count ? d.deqi_index : null,
      second:mi ? next.mi_fes.threshold : d.current_ma})
    while (trend.value[0]?.t < e.elapsed_s-60 || trend.value.length > 600) trend.value.shift()
  }
  snapshot.value = next
}

export function connect(url = base.value) {
  window.clearTimeout(retryTimer)
  source?.close()
  const gen = ++generation
  base.value = url
  localStorage.setItem('bridge',url)
  connected.value = false
  error.value = ''
  snapshot.value = undefined
  patients.value = []
  selected.value = ''
  historyRows.value = []
  historyRequest++
  openStream(url, gen)
}

function openStream(url:string, gen:number) {
  const stream = source = new EventSource(url+'/api/stream')
  stream.onopen = ()=>{
    if (gen !== generation) return
    void refreshPatients().catch(e=>error.value=String(e))
    void request<Snapshot>('state').then(s=>{if (gen === generation) accept(s)}).catch(()=>{})
  }
  stream.addEventListener('telemetry', ev=>{
    if (gen !== generation) return
    const next:Snapshot = JSON.parse(ev.data)
    connected.value = true
    accept(next)
  })
  stream.onerror = ()=>{
    if (gen !== generation) return
    connected.value = false
    // A non-200 proxy response can terminate native EventSource retries.
    if(stream.readyState === EventSource.CLOSED) {
      retryTimer = window.setTimeout(()=>openStream(url,gen),2500)
    }
  }
}
export function disconnect() { generation++; window.clearTimeout(retryTimer); source?.close() }

export async function command(path:string, data:object={}) {
  const emergency = path === 'safety/estop'
  if (busy.value && !emergency) return false
  const gen = generation
  if (!emergency) busy.value = true
  error.value = ''
  try {
    const next = await request<Snapshot>(path,data)
    if (gen === generation) accept(next)
    return true
  } catch (e) { error.value = String(e); return false }
  finally { if (!emergency) busy.value = false }
}

export async function savePatient(fields:Partial<PatientProfile>, id?:string) {
  busy.value = true
  try {
    const saved = await request<PatientProfile>(id?'patients/'+id:'patients',fields,id?'PATCH':'POST')
    await refreshPatients()
    selected.value = saved.id
  } finally { busy.value = false }
}
