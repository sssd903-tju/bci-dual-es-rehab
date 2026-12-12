<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Brain, Check, ListFilter, Pause, Play, RadioTower, SlidersHorizontal, UserRound, Square, X, MessageSquareText, Zap } from 'lucide-vue-next'
import { busy, command, connected, events, patient, selected } from '../services/consoleStore'
import { clock, parsePoints, phaseNames, sideName, type Mode, type Phase, type Side, type Snapshot } from '../types/protocol'
import PrecisionDial from '../components/PrecisionDial.vue'
import CorticalTopoMap from '../components/CorticalTopoMap.vue'
import AcupointAnatomyPanel from '../components/AcupointAnatomyPanel.vue'
import StimWaveformScope from '../components/StimWaveformScope.vue'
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
const isMi=computed(()=>mode.value==='mi_fes')
const prescription=computed(()=>parsePoints(points.value))
function togglePoint(name:string) {
  if(live.value)return
  const remaining=prescription.value.filter(p=>p!==name&&!name.split(' ').includes(p))
  if(remaining.length===prescription.value.length)remaining.push(name)
  points.value=remaining.join('，')
}
const instructions:Record<Phase,string>={
  idle:'准备就绪后开始训练',rest:'请放松，保持静息',cue:'请注意动作提示',
  imagery:'请想象手部抓握动作',feedback:'请观察动作反馈',iti:'请放松，等待下一轮',
  baseline:'请保持放松，采集基线',acupoint_stim:'请留意刺激感受',post_train_eval:'请保持静止，等待评估'
}
const guide=computed(()=>{
  if (!connected.value)return '已断开连接'
  if (props.data.hardware.estop_latched)return '急停已锁定'
  if (live.value)return engine.value.paused?'训练已暂停':engine.value.phase==='imagery'?'请想象'+sideName(side.value)+'手部抓握':instructions[engine.value.phase]
  return matches.value?'训练'+phaseNames[engine.value.state]:instructions.idle
})
function eventKind(text:string){
  if(/急停|故障|保护|不良/.test(text))return '警报'
  if(text.startsWith('模拟刺激'))return '刺激'
  if(text.startsWith('得气指数'))return '评估'
  return text.includes('训练')||text.startsWith('已')?'操作':'阶段'
}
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
  if(live.value||gated.value||!patient.value||patient.value.archived)return
  command('session/start',{patient_id:selected.value,mode:mode.value,duration_s:duration.value,
    target_side:side.value,acupoints:parsePoints(points.value),pace_realtime:true})
}
</script>
<template>
  <section class="view">
    <div class="heading">
      <div class="segmented modes" role="group" aria-label="训练模式">
        <button :disabled="live" :aria-pressed="isMi" :class="{chosen:isMi}" @click="mode='mi_fes'"><Brain/>模式 A · 脑控肌肉电刺激 <span>MI-FES</span></button>
        <button :disabled="live" :aria-pressed="!isMi" :class="{chosen:!isMi}" @click="mode='teas_deqi'"><Zap/>模式 B · 穴位电刺激得气闭环 <span>TEAS-Deqi</span></button>
      </div>
      <div class="summary row"><UserRound/><b>{{patient?.name||'未选择患者'}}</b>
        <template v-if="patient"><span>患侧 {{sideName(patient.affected_side)}}</span><span>FMA-UE {{patient.fma_ue??'—'}}</span><span>{{patient.tcm_syndrome||'未辨证'}}</span></template>
      </div>
    </div>
    <div class="duo cockpit">
      <form class="panel deck" @submit.prevent="start">
        <div class="row"><SlidersHorizontal/><h2>训练参数</h2>
          <span class="badge push dot" :class="{good:live&&!engine.paused}">{{engine.paused?'已暂停':matches?phaseNames[engine.state]:'待机'}}</span>
        </div>
        <div class="fields setup" :class="{teas:!isMi}">
          <label>训练时长 (s)<input type="number" min="1" max="3600" required v-model.number="duration" :disabled="live"></label>
          <template v-if="isMi">
            <label>训练侧<select v-model="side" :disabled="live"><option value="left">左侧</option><option value="right">右侧</option></select></label>
            <label>反馈通道<input readonly :value="'CH '+mi.fes_channel+'  ·  '+sideName(side)+'上肢'"></label>
          </template>
          <label v-else>穴位组合（逗号分隔）<input v-model="points" :disabled="live" placeholder="输入穴位或点击下方经络图"></label>
        </div>
        <div v-if="!isMi&&prescription.length" class="chips">
          <button type="button" v-for="(point,i) in prescription" :key="i" :disabled="live" @click="togglePoint(point)">{{point}}<X v-if="!live"/></button>
        </div>
        <div class="actions">
          <button class="primary" :disabled="live||gated||!patient||patient.archived"><Play fill="currentColor"/>开始训练</button>
          <button type="button" :disabled="!live||gated" @click="command(engine.paused?'session/resume':'session/pause')">
            <Play v-if="engine.paused"/><Pause v-else/>{{engine.paused?'继续':'暂停'}}
          </button>
          <button type="button" :disabled="!live||busy" @click="command('session/stop')"><Square/>停止</button>
        </div>
        <div class="progress">
          <div class="row"><MessageSquareText/><b aria-live="polite">{{guide}}</b>
            <b class="push">{{clock(elapsed)}} <span class="muted">/ {{clock(matches&&!live?engine.duration_s:duration||0)}}</span></b>
          </div>
          <div class="track"><i :style="{width:(matches?elapsed/engine.duration_s*100:0)+'%'}"/></div>
          <div class="steps">
            <div v-for="(phase,i) in phases" :key="phase" :class="{current:i===idx && live,passed:i<idx || (matches&&engine.state==='completed')}">
              <span><Check v-if="i<idx || (matches&&engine.state==='completed')"/><template v-else>{{i+1}}</template></span>{{phaseNames[phase]}}
            </div>
          </div>
        </div>
      </form>
      <section v-if="isMi" class="panel instrument">
        <div class="row"><Brain/><h2>运动意图解码</h2><span class="badge push dot" :class="{good:mi.intent_active&&connected}">{{!connected?'离线':mi.intent_active?'意图已确认':engine.paused?'已暂停':live?'解码中':matches?'末帧':'等待训练'}}</span></div>
        <div class="meter-body">
          <PrecisionDial :value="confidence" label="意图置信度" :marks="[mi.threshold]" percent :color="confidence>=mi.threshold?'var(--teal)':'var(--primary)'"/>
          <div class="metrics">
            <div>触发阈值<b class="warn">{{Math.round(mi.threshold*100)}}%</b></div>
            <div>连续命中<b>{{matches?mi.consecutive_hits:0}} / {{mi.required_hits}}</b></div>
            <div>冷却剩余<b>{{(matches?mi.cooldown_remaining_s:0).toFixed(1)}} s</b></div>
          </div>
        </div>
        <div class="strip row"><RadioTower/>FES {{!connected?'未知':mi.fes_active?'输出中':'未输出'}}<small class="push">刺激 {{matches?engine.trains_delivered:0}} 组 · {{side==='right'?'C3':'C4'}} 目标区</small></div>
      </section>
      <DeqiGaugePanel v-else :data="data" :matches="matches"/>
    </div>
    <div class="studio">
      <CorticalTopoMap :data="data" :mode="mode" :side="side" :matches="matches"/>
      <AcupointAnatomyPanel :data="data" :mode="mode" :side="side" :points="prescription" :matches="matches" @toggle="togglePoint"/>
      <StimWaveformScope :data="data" :mode="mode" :matches="matches"/>
    </div>
    <div class="duo lower">
      <TrendChart :mode="mode" :data="data" :matches="matches"/>
      <section class="panel">
        <div class="row"><ListFilter/><h2>训练事件</h2><small class="push">最新在前 · {{matches?events.length:0}} 条</small></div>
        <div v-if="matches && events.length" class="feed">
          <div v-for="event in events"><time>{{event.time}}</time><span class="badge" :data-kind="eventKind(event.text)">{{eventKind(event.text)}}</span>{{event.text}}</div>
        </div>
        <div v-else class="empty">暂无训练事件</div>
      </section>
    </div>
  </section>
</template>
