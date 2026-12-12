export type Mode = 'mi_fes' | 'teas_deqi'
export type Side = 'left' | 'right'
export type Phase = 'idle'|'rest'|'cue'|'imagery'|'feedback'|'iti'|'baseline'|'acupoint_stim'|'post_train_eval'
export type State = Phase | 'completed' | 'stopped' | 'estop' | 'fault'

export interface PatientProfile {
  id: string
  name: string
  affected_side: Side
  fma_ue: number | null
  mas: ''|'0'|'1'|'1+'|'2'|'3'|'4'
  tcm_syndrome: string
  acupoint_preset: string[]
  notes: string
  archived: boolean
  created_at: string
}
export interface SafetyLimits {
  max_current_ma: number
  max_pulse_width_us: number
  max_frequency_hz: number
  max_charge_uc: number
  max_duration_s: number
  max_step_ma: number
  min_ramp_s: number
  max_ramp_s: number
}
export interface SessionSummary {
  session_id: string
  patient_id: string
  patient_name: string
  started_at: string
  mode: Mode
  state: State
  target_side: Side
  acupoints: string[]
  duration_s: number
  samples: number
  trains: number
  assessments: number
  mi_hits: number
  mean_deqi: number | null
  peak_deqi: number | null
  blanked_samples: number
}
export interface EEGFrame {
  channels: string[]
  sample_rate: number
  timestamps: number[]
  samples_uv: number[][]
}
export interface Snapshot {
  instance_id: string
  revision: number
  engine: {
    running: boolean, paused: boolean, mode: Mode, state: State, phase: Phase,
    session_id: string, patient_id: string, patient_name: string, elapsed_s: number,
    duration_s: number, sample_index: number, trains_delivered: number,
    blanked_samples: number, calibrated: boolean, quality_ok: boolean, trial: number
  }
  hardware: {
    eeg_connected: boolean, eeg_source: 'synthetic'|'ultramicro', sample_rate: number,
    channels: string[], max_impedance_kohm: number, bad_channels: string[],
    stimulator_connected: boolean, stimulator_mode: string, watchdog_ok: boolean,
    estop_latched: boolean, estop_reason: string, output_active: boolean,
    watchdog_timeout_s: number
  }
  mi_fes: {
    intent_active: boolean, confidence: number, threshold: number, consecutive_hits: number,
    required_hits: number, target_side: Side, fes_channel: number, fes_active: boolean,
    cooldown_remaining_s: number, last_command: null | {
      channel: number, current_ma: number, pulse_width_us: number, frequency_hz: number,
      duration_s: number, waveform: string, ramp_up_s: number, ramp_down_s: number
    }
  }
  teas_deqi: {
    baseline_ready: boolean, baseline_progress: number, deqi_index: number, deqi_state: string,
    sub_scores: {theta_engagement: number, somatosensory_mu_mod: number,
      spectral_balance: number, functional_connectivity: number},
    discomfort_score: number, discomfort_threshold: number, current_ma: number, waveform: string,
    action: string, acupoints: string[], evaluations_count: number
  }
  eeg_frame: EEGFrame
  safety_limits: Record<Mode, SafetyLimits>
}
export const phaseNames: Record<State, string> = {
  idle:'待机', rest:'静息', cue:'提示', imagery:'运动想象', feedback:'反馈', iti:'间隔',
  baseline:'基线采集', acupoint_stim:'穴位刺激', post_train_eval:'刺激后评估',
  completed:'已完成', stopped:'已停止', estop:'已急停', fault:'故障',
}
export const modeNames = {mi_fes:'MI-FES', teas_deqi:'TEAS-Deqi'}
export const sideName = (side: Side) => side === 'left' ? '左侧' : '右侧'
export const clock = (s: number) => [Math.floor(s/60), Math.floor(s%60)].map(n=>String(n).padStart(2,'0')).join(':')
export const parsePoints = (s: string) => s.split(/[,，、]/).map(x=>x.trim()).filter(Boolean)
