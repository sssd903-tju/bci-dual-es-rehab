<script setup lang="ts">
import { computed } from 'vue'
import { ChartSpline } from 'lucide-vue-next'
import { trend } from '../services/consoleStore'
import type { Mode, Snapshot } from '../types/protocol'
const props = defineProps<{mode:Mode, data:Snapshot, matches:boolean}>()
const mi = computed(()=>props.mode==='mi_fes')
const end = computed(()=>Math.max(60,props.matches?props.data.engine.elapsed_s:0))
const max = computed(()=>mi.value?1:props.data.safety_limits.teas_deqi.max_current_ma)
function line(second:boolean) {
  if(!props.matches) return ''
  return trend.value.flatMap(p=>{
    const y = second?p.second/max.value:p.value
    return y===null?[]:[(p.t-end.value+60)*10+','+(100-y*100)]
  }).join(' ')
}
</script>
<template>
  <section class="panel chart">
    <div class="row"><ChartSpline/><h2>实时趋势</h2><small class="legend push">{{mi?'意图置信度':'得气 D(t)'}}</small><small class="legend alt">{{mi?'触发阈值':'设定电流 (mA)'}}</small></div>
    <div class="plot">
      <div v-for="i in [1,.75,.5,.25,0]" class="gridline" :style="{top:100-i*100+'%'}">
        <span>{{i}}</span><span v-if="!mi">{{+(i*max).toFixed(2)}}</span>
      </div>
      <svg viewBox="0 0 600 100" preserveAspectRatio="none" role="img" aria-label="最近六十秒训练趋势">
        <polyline :points="mi?'0,'+(100-data.mi_fes.threshold*100)+' 600,'+(100-data.mi_fes.threshold*100):line(true)" stroke="var(--amber)" stroke-dasharray="6 4"/>
        <polyline :points="line(false)" stroke="var(--primary)"/>
      </svg>
      <div v-if="!matches || !trend.length" class="placeholder">等待训练数据</div>
      <div class="ticks"><span v-for="i in [60,45,30,15,0]">{{Math.floor(end-i)}}s</span></div>
    </div>
  </section>
</template>
