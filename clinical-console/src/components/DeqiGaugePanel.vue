<script setup lang="ts">
import { computed } from 'vue'
import { Activity } from 'lucide-vue-next'
import type { Snapshot } from '../types/protocol'
const props = defineProps<{data:Snapshot, matches:boolean}>()
const d = computed(()=>props.data.teas_deqi)
const scores = {theta_engagement:'额中线 θ',somatosensory_mu_mod:'体感 μ 调制',spectral_balance:'频谱平衡',functional_connectivity:'功能连接'}
const waves:Record<string,string> = {continuous_low_2hz:'低频连续波',continuous_high_100hz:'高频连续波',dense_disperse_2_100hz:'疏密波',intermittent:'断续波'}
const states:Record<string,string> = {pending:'待评估',sub_threshold:'阈下',approaching:'接近得气',optimal_deqi:'守气',adapted_habituation:'适应',over_stimulated:'刺激过强',poor_signal:'信号不良'}
const valid = computed(()=>props.matches && d.value.evaluations_count>0)
</script>
<template>
  <section class="panel instrument">
    <div class="row"><Activity/><h2>得气指数 D(t)</h2><span class="badge good">{{valid?d.deqi_index.toFixed(2):'—'}} · {{valid?states[d.deqi_state]:'待评估'}}</span><small class="push">{{matches?d.evaluations_count:0}} 次评估</small></div>
    <div class="bars">
      <div v-for="(title,key) in scores">{{title}}<div class="track"><i :style="{width:(valid?d.sub_scores[key]*100:0)+'%'}"/></div>{{valid?d.sub_scores[key].toFixed(2):'—'}}</div>
      <div class="warn">EMG / 不适度<div class="track"><i :style="{width:(valid?d.discomfort_score*100:0)+'%'}"/><em :style="{left:d.discomfort_threshold*100+'%'}"/></div>{{valid?d.discomfort_score.toFixed(2):'—'}}</div>
    </div>
    <div class="strip row">{{matches?d.action:'等待基线'}}<small class="push">{{matches?waves[d.waveform]+' · 设定 '+d.current_ma.toFixed(2)+' mA':'未设定'}} · {{data.hardware.output_active?'输出中':'无输出'}}</small></div>
  </section>
</template>
