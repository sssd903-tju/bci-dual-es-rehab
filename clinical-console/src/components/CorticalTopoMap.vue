<script setup lang="ts">
import { computed } from 'vue';
import { live, affectedSide, config } from '../services/consoleStore';
const target = computed(() => affectedSide.value === 'left' ? 'C4' : 'C3');
const coords = [[120, 51], [120, 84], [65, 119], [120, 119], [175, 119], [77, 157], [163, 157], [120, 189]];
</script>

<template>
  <section class="scalp">
    <div class="section-header">
      <h2>感觉运动区</h2>
      <small>对侧 {{ target }}</small>
    </div>
    <svg viewBox="0 0 240 236" role="img" :aria-label="'μ 节律 ERD 地形图，对侧导联 ' + target">
      <defs>
        <radialGradient id="erd">
          <stop stop-color="var(--success)"/>
          <stop offset="1" stop-color="var(--success)" stop-opacity="0"/>
        </radialGradient>
      </defs>
      <g stroke="#adbfd0" fill="#f8fafc" stroke-width="1.5">
        <path d="M106 24l14-17 14 17M24 102Q-2 118 24 140M216 102Q242 118 216 140"/>
        <circle cx="120" cy="122" r="100"/>
        <path d="M20 120H220M120 22V222M36 69Q120 102 204 69M36 173Q120 140 204 173" stroke-dasharray="3 4" fill="none"/>
      </g>
      <g v-for="([x,y],i) in coords" :key="config!.channels[i]" :transform="'translate('+x+' '+y+')'">
        <circle v-if="live!.mi.valid" r="42" fill="url(#erd)" :opacity="Math.min(1,Math.max(0,-live!.eeg.topo[i]/10))"/>
        <circle r="15" :fill="config!.channels[i] === target ? 'var(--primary)' : 'white'" stroke="#b5c7d5"/>
        <text y="4" text-anchor="middle" :fill="config!.channels[i]===target?'white':'#28445b'">
          {{config!.channels[i]}}
        </text>
      </g>
    </svg>
    <div class="row-between">
      <small>μ 节律 ERD</small>
      <b v-if="live!.mi.valid">{{ live!.eeg.topo[target === 'C3' ? 2 : 4] }} dB</b>
      <small v-else>等待想象窗</small>
    </div>
  </section>
</template>

<style scoped>
.scalp {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 4px 4px 12px;
  border-bottom: 1px solid var(--line);
}
svg { flex: 1; width: 100%; height: 0; }
text { font-size: var(--fs-meta); }
small { color: var(--muted); }
</style>
