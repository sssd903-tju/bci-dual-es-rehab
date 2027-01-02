<script setup lang="ts">
import { OctagonPause } from "lucide-vue-next";
import { live, online, control, config } from "../services/consoleStore";
</script>

<template>
  <div class="sidebar-status">
    <div class="status-line">
      <span class="status-device">脑电</span>
      <span class="status-value">
        <span class="dot" :class="!online || live?.paused ? 'warn' : live?.eeg.quality ? 'ok' : ''"></span>
        {{ online ? config?.fs + " Hz · 模拟" : "离线" }}
      </span>
    </div>
    <div class="status-line">
      <span class="status-device">FES 刺激器</span>
      <span class="status-value">
        <span class="dot" :class="live?.safety.latched ? 'fault' : !online ? 'warn' : live?.safety.active ? 'ok' : ''"></span>
        {{ !online ? "离线" : live?.safety.latched ? "已锁存" : live?.safety.active ? "模拟输出" : live?.safety.authorized ? "已授权" : "模拟待机" }}
      </span>
    </div>
    <span>仅供仿真，禁止人体使用</span>
  </div>
  <button class="btn emergency" :disabled="!online || live?.safety.latched" @click="control('estop')">
    <OctagonPause :size="16" />急停 E-Stop
  </button>
</template>

<style scoped>
.emergency:not(:disabled) { color: var(--danger); border-color: var(--danger); font-weight: 600; }
.emergency:hover:not(:disabled) { background: var(--danger); color: var(--surface); }
</style>
