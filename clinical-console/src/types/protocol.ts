export type GestureId = 'hand_open' | 'full_grasp' | 'pinch_grip' | 'wrist_extension' | 'tripod_grasp';
export type Arm = 'arm_a_active' | 'arm_c_block1_active';
export type Side = 'left' | 'right';

export interface Gesture {
  id: GestureId;
  name: string;
  muscle: string;
  channel: number;
}

export interface Patient {
  patient_id: string;
  name: string;
  affected_side: Side;
  fma_ue: number;
  mas: string;
  tcm_syndrome: string;
  default_gesture: GestureId;
  notes: string;
  archived: boolean;
}

export interface Fes {
  current_ma: number;
  width_us: number;
  frequency_hz: number;
}

export interface Command extends Fes {
  channel: number;
  duration_ms: number;
  ramp_up_ms: number;
  ramp_down_ms: number;
}

export interface Limits extends Fes {
  charge_uc: number;
  duration_ms: number;
  step_ma: number;
  watchdog_s: number;
}

export interface Config {
  fs: number;
  channels: string[];
  trials: number;
  pre_seconds: number;
  post_seconds: number;
  tau_mi: number;
  dwell: number;
  refractory_seconds: number;
  impedance_kohm: number;
  safety: Limits;
  gestures: Record<GestureId, Command>;
}
export type Phase = 'idle' | 'pre_resting' | 'rest' | 'cue' | 'imagery' | 'feedback' | 'iti' | 'post_resting' | 'complete' | 'aborted';

export interface Plan {
  session_id: string;
  patient_id: string;
  affected_side: Side;
  gesture_id: GestureId;
  protocol_arm: Arm;
  trials: number;
  pre_seconds: number;
  post_seconds: number;
  fes: Command;
  decoder: string;
  started_at: string;
}

export interface HistoryRow extends Plan {
  ready: boolean;
  status: 'complete' | 'aborted';
  results: {
    trial: number;
    hit: boolean;
    erd_db: number;
    confidence: number;
    trains: number;
    latency_ms: number | null;
    confirmed_ms: number | null;
    emg_tension: number;
    valid_windows: number;
    interrupted?: boolean;
  }[];
}

export interface State {
  snapshot_seq: number;
  session_id: string;
  patient_id: string;
  plan: Plan | null;
  phase: Phase;
  running: boolean;
  paused: boolean;
  trial: number;
  elapsed: number;
  total: number;
  remaining: number;
  hits: number;
  mi: {
    confidence: number;
    erd_db: number;
    ready: boolean;
    dwell: number;
    valid: boolean;
  };
  safety: {
    latched: boolean;
    active: boolean;
    authorized: boolean;
    fault: string;
  };
  events: {
    sample: number;
    label: string;
    trial: number;
  }[];
  eeg: {
    samples: number[][];
    end: number;
    quality: boolean;
    blank: number;
    bad: boolean[];
    impedance: (number | null)[];
    topo: number[];
  };
}

export interface Calibration {
  saved: boolean;
  stats: null | {
    epochs: number;
    cv: number;
    erd_db: number;
  };
}

export interface EEG0Baseline {
  bandpowers: Record<'mu' | 'theta' | 'beta' | 'emg', Record<string, number>>;
  bsi: number;
  quality: number;
  samples: number;
}

export interface EEG1Handoff extends Pick<Plan, 'patient_id' | 'session_id' | 'protocol_arm' | 'gesture_id' | 'affected_side'> {
  schema_version: 'eeg1_handoff.v1';
  eeg0_summary: EEG0Baseline;
  eeg1_summary: EEG0Baseline;
  mi_fes_metrics: {
    trials_total: number;
    trials_triggered: number;
    trains_delivered: number;
    trigger_rate: number;
    mean_erd_db: number;
    mean_confidence: number;
    fatigue_slope: number;
    emg_tension_ratio: number;
  };
  delta_eeg1_minus_eeg0: {
    contralateral_mu_change_db: number;
    bilateral_symmetry_delta: number;
    emg_change_ratio: number;
  };
  downstream_teas_hint: {
    central_drive_level: 'low' | 'moderate' | 'high';
    emg_tension_alert: boolean;
    suggested_next_strategy: 'facilitate_dense_disperse' | 'relax_conservative' | 'rest_first';
    note: string;
  };
}
