<script setup lang="ts">
import { computed, ref } from 'vue';
import { scope } from '../services/canvas';
import { fes, config, live as session, online, validFes } from '../services/consoleStore';
import type { Command } from '../types/protocol';

const props = defineProps<{ live?: boolean; command?: Command }>();
// A recorded session keeps its accepted command even while the next prescription is edited.
const pulse = computed(() => props.command ?? (validFes.value ? fes : undefined));
const charge = computed(() => pulse.value ? pulse.value.current_ma * pulse.value.width_us / 1000 : 0);
const active = computed(() => online.value && session.value?.safety.active);
const status = computed(() => {
  if (!online.value) return '信号中断';
  if (session.value?.safety.latched) return '已锁存';
  if (session.value?.paused) return '已暂停';
  return active.value ? '模拟输出' : '待机';
});
const canvas = ref<HTMLCanvasElement>();
scope(canvas, (c, w, h) => {
  if (!pulse.value) return;
  const center = h / 2, amp = h * .44 * pulse.value.current_ma / config.value!.safety.step_ma;
  const width = w * pulse.value.width_us / 2000;
  c.strokeStyle = '#e2e8f0';
  c.lineWidth = 1;
  c.beginPath();
  for (let i = 1; i < 10; i++) {
    c.moveTo(i * w / 10, 0);
    c.lineTo(i * w / 10, h);
  }
  c.stroke();
  c.strokeStyle = active.value ? '#0f766e' : '#0f4c81';
  c.lineWidth = 1.5;
  c.beginPath();
  c.moveTo(0, center);
  const x = w / 2 - width;
  c.lineTo(x, center);
  c.lineTo(x, center - amp);
  c.lineTo(w / 2, center - amp);
  c.lineTo(w / 2, center + amp);
  c.lineTo(w - x, center + amp);
  c.lineTo(w - x, center);
  c.lineTo(w, center);
  c.stroke();
});
</script>

<template>
  <div class="pulse tabular" :class="{ monitor: live }">
    <div class="row-between" v-if="live">
      <div class="row">
        <h2>FES 设定波形</h2>
        <small :class="{ active }">{{ status }}</small>
      </div>
      <span v-if="pulse">{{ pulse.current_ma }} mA · {{ pulse.width_us }} μs · {{ pulse.frequency_hz }} Hz</span>
      <span v-else>参数无效</span>
    </div>
    <div class="row-between caption">
      <small>对称双相脉冲 · 2 ms<template v-if="!live"> · 设定波形</template></small>
      <div class="row">
        <small>单相电荷</small>
        <strong>{{ pulse ? charge.toFixed(2) : '—' }} / {{ config!.safety.charge_uc }} μC</strong>
        <progress aria-label="单相电荷" :max="config!.safety.charge_uc" :value="charge" />
      </div>
    </div>
    <canvas ref="canvas" role="img" aria-label="对称双相脉冲设定波形"></canvas>
  </div>
</template>

<style scoped>
.pulse {
  display: flex;
  flex-direction: column;
  gap: 6px;
  height: 80px;
  color: var(--ink-secondary);
  min-width: 0;
}
.monitor { height: auto; gap: 10px; }
.monitor .caption { order: 1; }
small { color: var(--muted); }
.active { color: var(--success); font-weight: 600; }
strong { color: var(--ink); font-weight: 600; }
canvas { width: 100%; flex: 1; min-height: 32px; height: 0; border: 1px solid var(--line); }
progress {
  appearance: none;
  width: 56px;
  height: 4px;
  border: 0;
  background: var(--line);
}
progress::-webkit-progress-bar { background: var(--line); }
progress::-webkit-progress-value { background: var(--success); }
progress::-moz-progress-bar { background: var(--success); }
</style>
