<script setup lang="ts">
import { computed } from 'vue'
import { Cable, ScanLine } from 'lucide-vue-next'
import CorticalTopoMap from '../components/CorticalTopoMap.vue'
import EegWaveformCanvas from '../components/EegWaveformCanvas.vue'
import { modeNames, type Snapshot } from '../types/protocol'
const props=defineProps<{data:Snapshot}>()
const e=computed(()=>props.data.engine)
const hw=computed(()=>props.data.hardware)
</script>
<template>
  <section class="view">
    <div class="heading"><h1>脑电信号与校准</h1><span class="badge">{{e.patient_name || '暂无训练'}} · {{e.running?e.paused?'暂停':'采集中':e.session_id?'末帧':'待机'}}</span></div>
    <div class="duo signals">
      <EegWaveformCanvas :data="data"/>
      <CorticalTopoMap :data="data" :mode="e.mode" :side="data.mi_fes.target_side" :matches="!!e.session_id"/>
    </div>
    <div class="duo">
      <section class="panel stack">
        <div class="row"><Cable/><h2>导联与阻抗</h2><small class="push">阻抗上限 {{hw.max_impedance_kohm}} kΩ</small></div>
        <div class="leads">
          <div v-for="ch in hw.channels" :class="{bad:hw.bad_channels.includes(ch)}"><b>{{ch}}</b><small :class="hw.bad_channels.includes(ch)?'red':'ok'">{{hw.bad_channels.includes(ch)?'异常':e.sample_index?'正常':'待机'}}</small></div>
        </div>
        <small>{{hw.sample_rate}} Hz 采样 · 合成信号仅提供导联标记，无实测阻抗。</small>
      </section>
      <section class="panel stack">
        <div class="row"><ScanLine/><h2>伪迹消隐与自动校准</h2></div>
        <div class="metrics">
          <div>已消隐 / 采样点<b>{{e.blanked_samples}} / {{e.sample_index}}</b></div>
          <div>阶段质量<b>{{!e.sample_index?'—':e.quality_ok?'通过':'消隐或无效'}}</b></div>
          <div>{{modeNames[e.mode]}} · {{e.mode==='mi_fes'?'ERD 解码':'得气基线'}}<b>{{e.calibrated?'校准完成':e.running?'校准中':'未校准'}}</b></div>
          <div v-if="e.mode==='teas_deqi'">基线进度<b>{{Math.round(data.teas_deqi.baseline_progress*100)}}%</b></div>
        </div>
        <small>训练开始后自动校准，仅使用已采集的静息或基线窗口。</small>
      </section>
    </div>
  </section>
</template>

<style scoped>
@media(min-width:1011px){.signals {grid-template-columns:minmax(0,1.85fr) minmax(300px,1fr)}}
.leads>div {border:1px solid var(--line);padding:12px;background:var(--rail)}
.leads small {margin-top:5px}
.leads .bad {background:var(--danger-soft);border-color:var(--danger)}
</style>
