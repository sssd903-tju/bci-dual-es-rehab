import config from '../../../configs/default_system.json'
import type { Snapshot } from '../types/protocol'

// For layout and parameter previews only. Never feed this into the stream store.
const {eeg,mi,teas}=config
export const standby:Snapshot={
  instance_id:'',revision:0,
  engine:{
    running:false,paused:false,mode:'mi_fes',state:'idle',phase:'idle',session_id:'',patient_id:'',
    patient_name:'',elapsed_s:0,duration_s:60,sample_index:0,trains_delivered:0,blanked_samples:0,
    calibrated:false,quality_ok:false,trial:0
  },
  hardware:{
    eeg_connected:false,eeg_source:'synthetic',sample_rate:eeg.fs,channels:eeg.channels,
    max_impedance_kohm:eeg.max_impedance_kohm,bad_channels:[],stimulator_connected:false,
    stimulator_mode:'mock',watchdog_ok:false,estop_latched:false,estop_reason:'',output_active:false,
    watchdog_timeout_s:config.watchdog_timeout_s
  },
  mi_fes:{
    intent_active:false,confidence:0,threshold:mi.confidence_threshold,consecutive_hits:0,
    required_hits:mi.min_consecutive_hits,target_side:'right',fes_channel:mi.channel,fes_active:false,
    cooldown_remaining_s:0,last_command:null
  },
  teas_deqi:{
    baseline_ready:false,baseline_progress:0,deqi_index:0,deqi_state:'pending',
    sub_scores:{theta_engagement:0,somatosensory_mu_mod:0,spectral_balance:0,functional_connectivity:0},
    discomfort_score:0,discomfort_threshold:teas.discomfort_threshold,current_ma:teas.current_ma,
    waveform:teas.waveform,action:'',acupoints:[],evaluations_count:0
  },
  eeg_frame:{channels:eeg.channels,sample_rate:eeg.fs/Math.max(1,Math.round(eeg.fs/62.5)),
    timestamps:[],samples_uv:eeg.channels.map(()=>[])},
  safety_limits:{mi_fes:config.fes_limits,teas_deqi:config.teas_limits}
}
