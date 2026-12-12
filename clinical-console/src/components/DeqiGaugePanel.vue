<script setup lang="ts">
import { computed } from 'vue'
import { Activity, ShieldAlert } from 'lucide-vue-next'
import type { Snapshot } from '../types/protocol'
import PrecisionDial from './PrecisionDial.vue'
const props=defineProps<{data:Snapshot,matches:boolean}>()
const d=computed(()=>props.data.teas_deqi)
const states:Record<string,[string,string]>={
  pending:['待评估','muted'], sub_threshold:['阈下探索','muted'], approaching:['接近得气','primary'],
  optimal_deqi:['守气维持','teal'], adapted_habituation:['适应换波','amber'],
  over_stimulated:['过刺激衰减','danger'],poor_signal:['信号不良','amber']
}
const valid=computed(()=>props.matches && d.value.evaluations_count>0)
const override=computed(()=>valid.value && d.value.discomfort_score>=d.value.discomfort_threshold)
const state=computed(()=>states[override.value?'over_stimulated':valid.value?d.value.deqi_state:'pending']??states.pending)
const axes=[
  ['额中线 θ','theta_engagement',0,-1,130,15],
  ['体感 μ 调制','somatosensory_mu_mod',1,0,222,92],
  ['频谱平衡','spectral_balance',0,1,130,176],
  ['功能连接','functional_connectivity',-1,0,34,92]
] as const
const vertices=computed(()=>axes.map(([,key,dx,dy])=>{
  const r=valid.value?d.value.sub_scores[key]*60:0
  return [130+r*dx,100+r*dy]
}))
</script>
<template>
  <section class="panel instrument">
    <div class="row"><Activity/><h2>得气指数 D(t)</h2><span class="badge" :class="'state-'+state[1]">{{state[0]}}</span><small class="push">评估 {{matches?d.evaluations_count:0}} 次</small></div>
    <div class="meter-body deqi">
      <PrecisionDial :value="valid?d.deqi_index:null" label="得气指数" :marks="[.35,.65]" :color="'var(--'+state[1]+')'"/>
      <svg class="radar" viewBox="0 0 260 200" role="img" aria-label="得气四维神经生理雷达">
        <g stroke="#c4d6e1" fill="none">
          <path v-for="r in [60,45,30,15]" :d="'M130 '+(100-r)+'l'+r+' '+r+' -'+r+' '+r+' -'+r+' -'+r+'Z'"/>
          <path d="M130 40V160M70 100H190"/>
        </g>
        <polygon :points="vertices.join(' ')" fill="#0F766E30" stroke="var(--teal)" stroke-width="2"/>
        <circle v-if="valid" v-for="[x,y] in vertices" :cx="x" :cy="y" r="4" fill="var(--teal)" stroke="white"/>
        <text v-for="[name,key,,,x,y] in axes" :x="x" :y="y" text-anchor="middle" font-size="13" fill="var(--muted)">
          {{name}}<tspan :x="x" dy="17" fill="var(--teal)" font-weight="600" font-size="15">{{valid?d.sub_scores[key].toFixed(2):'—'}}</tspan>
        </text>
      </svg>
    </div>
    <div class="guard" :class="{override}" role="status">
      <div class="row"><ShieldAlert/>EMG / 不适度 <b>{{valid?d.discomfort_score.toFixed(2):'—'}}</b>
        <small class="push">{{override?'已触发保护':matches?d.action:'等待基线'}} · 阈值 {{d.discomfort_threshold.toFixed(2)}}</small>
      </div>
      <div class="track"><i :style="{width:(valid?d.discomfort_score*100:0)+'%'}"/><em :style="{left:d.discomfort_threshold*100+'%'}"/></div>
    </div>
  </section>
</template>
<style scoped>
.deqi {grid-template-columns:44% 56%;gap:0}
.radar {width:100%;max-height:205px}
.guard {border-radius:8px;padding:10px 12px 13px;background:var(--surface-subtle);font-size:13px}
.guard .track {margin-top:9px;background:#dfe6ee}
.guard svg {color:var(--amber)}
.override {background:var(--danger-soft);color:var(--danger)}
.override i {background:var(--danger);transition:none}
.override small,.override svg {color:inherit}
.state-muted {background:var(--surface-subtle);color:var(--muted)}
.state-danger {background:var(--danger-soft);color:var(--danger)}
.state-teal {background:var(--teal-soft);color:var(--teal)}
.state-amber {background:var(--amber-soft);color:var(--amber)}
</style>
