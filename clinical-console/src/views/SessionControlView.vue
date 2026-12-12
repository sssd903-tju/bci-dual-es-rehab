<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Brain, Check, ListFilter, Pause, Play, RadioTower, SlidersHorizontal, Square, Zap } from 'lucide-vue-next'
import { busy, command, connected, events, patient, selected } from '../services/consoleStore'
import { clock, parsePoints, phaseNames, sideName, type Mode, type Phase, type Side, type Snapshot } from '../types/protocol'
import TrendChart from '../components/TrendChart.vue'
import DeqiGaugePanel from '../components/DeqiGaugePanel.vue'

const props = defineProps<{data:Snapshot}>()
const engine = computed(()=>props.data.engine)
const mode = ref<Mode>('mi_fes')
const side = ref<Side>('right')
const duration = ref(60)
const points = ref('')
const mi = computed(()=>props.data.mi_fes)
const matches = computed(()=>engine.value.patient_id===selected.value && mode.value===engine.value.mode && !!engine.value.session_id)
const elapsed = computed(()=>matches.value ? engine.value.elapsed_s : 0)
const live = computed(()=>engine.value.running)
const gated = computed(()=>busy.value || !connected.value || props.data.hardware.estop_latched)
const phases = computed<Phase[]>(()=>mode.value==='mi_fes' ? ['rest','cue','imagery','feedback','iti'] :
  ['baseline','acupoint_stim','post_train_eval','rest'])
const idx = computed(()=>matches.value ? phases.value.indexOf(engine.value.phase) : -1)
const confidence = computed(()=>matches.value ? mi.value.confidence : 0)
const last = computed(()=>matches.value ? mi.value.last_command : null)
watch([patient,()=>engine.value.session_id,live],()=>{
  if(live.value || (matches.value && engine.value.session_id)) {
    mode.value=engine.value.mode
    side.value=mi.value.target_side
    duration.value=engine.value.duration_s
    points.value=props.data.teas_deqi.acupoints.join('，')
  } else {
    side.value=patient.value?.affected_side || 'right'
    points.value=patient.value?.acupoint_preset.join('，') || ''
  }
},{immediate:true})
function start() {
  command('session/start',{patient_id:selected.value,mode:mode.value,duration_s:duration.value,
    target_side:side.value,acupoints:parsePoints(points.value),pace_realtime:true})
}
</script>
<template>
  <section class="view">
    <div class="heading">
      <h1>双模式控制台</h1>
      <div class="segmented">
        <button :disabled="live" :class="{chosen:mode==='mi_fes'}" @click="mode='mi_fes'"><Brain/>MI-FES</button>
        <button :disabled="live" :class="{chosen:mode==='teas_deqi'}" @click="mode='teas_deqi'"><Zap/>TEAS-Deqi</button>
      </div>
    </div>
    <div class="duo">
      <form class="panel deck" @submit.prevent="start">
        <div class="row"><SlidersHorizontal/><h2>训练参数</h2><span class="badge push">{{mode==='mi_fes'?'运动想象 · 功能性电刺激':'穴位电刺激 · 得气反馈'}}</span></div>
        <div class="fields">
          <label>当前患者<input readonly :value="live?engine.patient_name:patient?.name||'请先选择档案'"></label>
          <label>训练时长（秒）<input type="number" min="1" max="3600" required v-model.number="duration" :disabled="live"></label>
          <label v-if="mode==='mi_fes'">训练侧<select v-model="side" :disabled="live"><option value="left">左侧</option><option value="right">右侧</option></select></label>
          <label v-if="mode==='mi_fes'">反馈通道<input readonly :value="'CH '+mi.fes_channel+'  ·  '+sideName(side)+'上肢'"></label>
          <label v-else class="wide">穴位组合（逗号分隔）<input v-model="points" :disabled="live" placeholder="未设置穴位"></label>
        </div>
        <div class="actions">
          <button class="primary" :disabled="live||gated||!patient||patient.archived"><Play/>开始训练</button>
          <button type="button" :disabled="!live||gated" @click="command(engine.paused?'session/resume':'session/pause')">
            <Play v-if="engine.paused"/><Pause v-else/>{{engine.paused?'继续':'暂停'}}
          </button>
          <button type="button" :disabled="!live||busy" @click="command('session/stop')"><Square/>停止</button>
        </div>
      </form>
      <section v-if="mode==='mi_fes'" class="panel instrument">
        <div class="row"><Brain/><h2>运动意图解码</h2><span class="badge push" :class="{good:mi.intent_active}">{{mi.intent_active?'意图已确认':live?'解码中':'等待训练'}}</span></div>
        <div class="meter-body">
          <div class="dial">
            <svg viewBox="0 0 120 120" aria-hidden="true">
              <circle cx="60" cy="60" r="49" pathLength="100" stroke="var(--line)" stroke-dasharray="77 100"/>
              <circle cx="60" cy="60" r="49" pathLength="100" stroke="var(--primary)" :stroke-dasharray="(confidence*77)+' 100'"/>
              <path d="M 102 60 H 116" :transform="'rotate('+mi.threshold*277.2+' 60 60)'" stroke="var(--amber)" stroke-width="2"/>
            </svg>
            <div><strong>{{Math.round(confidence*100)}}<small>%</small></strong><small>意图置信度</small></div>
          </div>
          <div class="metrics">
            <div>触发阈值<b>{{Math.round(mi.threshold*100)}}%</b></div>
            <div>连续命中<b>{{matches?mi.consecutive_hits:0}} / {{mi.required_hits}}</b></div>
            <div>冷却剩余<b>{{(matches?mi.cooldown_remaining_s:0).toFixed(1)}} s</b></div>
          </div>
        </div>
        <div class="strip row"><RadioTower/>FES {{mi.fes_active?'输出中':'未输出'}}<small class="push">{{last?'上次 '+last.current_ma+' mA · '+last.frequency_hz+' Hz · '+last.pulse_width_us+' μs':'暂无刺激指令'}}</small></div>
      </section>
      <DeqiGaugePanel v-else :data="data" :matches="matches"/>
    </div>
    <section class="panel progress">
      <div class="row"><h2>训练进程</h2><span class="badge" :class="{good:live&&!engine.paused}">
        {{engine.paused?'已暂停':matches?phaseNames[engine.state]:'待机'}}
      </span><small>刺激 {{matches?engine.trains_delivered:0}} 组</small>
      <b class="push">{{clock(elapsed)}} <span class="muted">/ {{clock(matches&&!live?engine.duration_s:duration||0)}}</span></b></div>
      <div class="track"><i :style="{width:(matches?elapsed/engine.duration_s*100:0)+'%'}"/></div>
      <div class="steps">
        <div v-for="(phase,i) in phases" :class="{current:i===idx && live,passed:i<idx || (matches&&engine.state==='completed')}">
          <span><Check v-if="i<idx || (matches&&engine.state==='completed')"/><template v-else>{{i+1}}</template></span>{{phaseNames[phase]}}
        </div>
      </div>
    </section>
    <div class="duo lower">
      <TrendChart :mode="mode" :data="data" :matches="matches"/>
      <section class="panel">
        <div class="row"><ListFilter/><h2>训练事件</h2><small class="push">最近在前</small></div>
        <div v-if="matches && events.length" class="feed"><div v-for="event in events"><time>{{event.time}}</time>{{event.text}}</div></div>
        <div v-else class="empty">暂无训练事件</div>
      </section>
    </div>
  </section>
</template>
