<script setup lang="ts">
import { computed } from 'vue';
import { trend, config } from '../services/consoleStore';
const points = computed(() => trend.value.map((v, i) => [(150 - trend.value.length + i) * 3, 72 - 68 * v].join(',')).join(' '));
</script>

<template>
  <div class="chart">
    <div class="row between"><b>意图置信度 · 15 s</b><small>┄ 阈值 {{config?.tau_mi}}</small></div>
    <svg viewBox="0 0 450 76" preserveAspectRatio="none">
      <path v-for="x in 11" :d="'M'+(x-1)*45+' 4v68'" stroke="#edf1f6"/>
      <path v-for="y in [4,38,72]" :d="'M0 '+y+'h450'" stroke="#dae3ec"/>
      <path :d="'M0 '+(72-68*config!.tau_mi)+'h450'" stroke="#b45309" stroke-dasharray="5 4"/>
      <polyline :points="points" fill="none" stroke="#0f766e" stroke-width="2" vector-effect="non-scaling-stroke"/>
    </svg>
  </div>
</template>
