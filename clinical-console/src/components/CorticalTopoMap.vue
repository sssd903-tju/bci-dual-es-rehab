<script setup lang="ts">
import { computed } from 'vue';
import { live, affectedSide, config } from '../services/consoleStore';
const target = computed(() => affectedSide.value === 'left' ? 'C4' : 'C3');
const coords = [[120, 51], [120, 84], [65, 119], [120, 119], [175, 119], [77, 157], [163, 157], [120, 189]];
</script>

<template>
  <section class="panel scalp">
    <div class="row between"><h2>感觉运动区</h2><span class="badge teal">对侧 {{target}}</span></div>
    <svg viewBox="0 0 240 236">
      <defs>
        <radialGradient id="erd">
          <stop stop-color="#0f766e"/>
          <stop offset="1" stop-color="#0f766e" stop-opacity="0"/>
        </radialGradient>
      </defs>
      <g stroke="#adbfd0" fill="#f8fafc" stroke-width="1.5">
        <path d="M106 24l14-17 14 17M24 102Q-2 118 24 140M216 102Q242 118 216 140"/>
        <circle cx="120" cy="122" r="100"/>
        <path d="M20 120H220M120 22V222M36 69Q120 102 204 69M36 173Q120 140 204 173" stroke-dasharray="3 4" fill="none"/>
      </g>
      <g v-for="([x,y],i) in coords" :key="config!.channels[i]" :transform="'translate('+x+' '+y+')'">
        <circle v-if="live!.mi.valid" r="42" fill="url(#erd)" :opacity="Math.min(1,Math.max(0,-live!.eeg.topo[i]/10))"/>
        <circle r="15" :fill="config!.channels[i]===target?'#0f766e':'white'" stroke="#b5c7d5"/>
        <text y="4" text-anchor="middle" :fill="config!.channels[i]===target?'white':'#28445b'">
          {{config!.channels[i]}}
        </text>
      </g>
    </svg>
    <div class="row between">
      <small>μ 节律 ERD</small>
      <b>{{live!.mi.valid?live!.eeg.topo[target==='C3'?2:4]+' dB':'等待想象窗'}}</b>
    </div>
  </section>
</template>
