<script setup lang="ts">
import { computed } from 'vue';
import { config, fes, live as session, online, validFes } from '../services/consoleStore';
import { biphasicTrace } from '../services/scopes';
import type { Command } from '../types/protocol';

const props = defineProps<{ live?: boolean; command?: Command }>();
// An accepted session command is independent of edits to the next prescription.
const pulse = computed(() => props.command ?? (validFes.value ? fes : undefined));
const trace = computed(() => pulse.value && biphasicTrace(pulse.value));
const limits = computed(() => config.value!.safety);
const amplitude = computed(() => 1.2 * Math.min(limits.value.current_ma, limits.value.step_ma));
const plots = computed(() => [
  { label: '双相脉冲列', ms: 120, divisions: 6, path: trace.value?.train },
  { label: '单脉冲', ms: 1, divisions: 4, path: trace.value?.detail },
]);
const status = computed(() => {
  if (!online.value) return { text: '信号中断', tone: 'fault' };
  if (session.value?.safety.latched) return { text: '已锁存', tone: 'fault' };
  if (session.value?.paused) return { text: '已暂停', tone: 'warn' };
  if (session.value?.safety.active) return { text: '模拟输出', tone: 'ok' };
  return { text: '待机', tone: '' };
});
</script>

<template>
  <div class="pulse tabular" :class="{ monitor: live, active: status.tone === 'ok' }">
    <div v-if="live" class="row-between heading">
      <div class="row">
        <h2>FES 设定波形</h2>
        <small class="status-text" :class="status.tone">{{ status.text }}</small>
      </div>
      <span v-if="pulse">{{ pulse.current_ma }} mA · {{ pulse.width_us }} µs · {{ pulse.frequency_hz }} Hz</span>
    </div>
    <div class="plots">
      <div v-for="plot in plots" :key="plot.ms" class="plot">
        <small>{{ plot.label }} · {{ plot.ms }} ms</small>
        <div class="trace">
          <svg role="img" :aria-label="plot.label + '设定波形，' + plot.ms + ' ms'"
            :viewBox="`0 ${-amplitude} ${plot.ms} ${2 * amplitude}`" preserveAspectRatio="none">
            <line v-for="i in plot.divisions - 1" :key="i" :x1="i * plot.ms / plot.divisions"
              :x2="i * plot.ms / plot.divisions" :y1="-amplitude" :y2="amplitude" />
            <line :x2="plot.ms" />
            <path v-if="plot.path" :d="plot.path" />
          </svg>
        </div>
      </div>
    </div>
    <div class="row-between caption">
      <small v-if="trace">周期 {{ trace.period.toFixed(1) }} ms</small>
      <small v-else class="invalid">参数无效</small>
      <div class="row">
        <small>单相电荷</small>
        <strong>{{ trace ? trace.charge.toFixed(2) : '—' }} / {{ limits.charge_uc }} µC</strong>
        <progress aria-label="单相电荷" :max="limits.charge_uc" :value="trace?.charge ?? 0" />
      </div>
    </div>
  </div>
</template>

<style scoped>
.pulse {
  --trace: var(--primary);
  display: flex;
  flex-direction: column;
  gap: 4px;
  height: clamp(88px, 14cqh, 116px);
  min-width: 0;
  color: var(--ink-secondary);
}
.monitor { height: auto; gap: 8px; }
.active { --trace: var(--success); }
.heading { flex-wrap: wrap; gap: 2px 8px; }
.plots {
  display: grid;
  grid-template-columns: minmax(0, 2fr) minmax(90px, 1fr);
  gap: 16px;
  flex: 1;
  min-height: 0;
}
.plot { display: grid; grid-template-rows: auto minmax(0, 1fr); gap: 4px; }
.trace { position: relative; overflow: hidden; border: 1px solid var(--line); }
svg { position: absolute; inset: 0; width: 100%; height: 100%; }
line, path { fill: none; vector-effect: non-scaling-stroke; }
line { stroke: var(--line); }
path { stroke: var(--trace); stroke-width: 1.5; }
/* Compositor-only sweep over the train. The single-pulse reference stays still. */
.active .plot:first-child .trace::after {
  content: "";
  position: absolute;
  inset: 0 80% 0 0;
  background: linear-gradient(to right, transparent, var(--success));
  opacity: .15;
  border-right: 1px solid var(--success);
  transform: translateX(-100%);
  animation: sweep 1s linear infinite;
}
@keyframes sweep { to { transform: translateX(500%); } }
small { color: var(--muted); }
.invalid { color: var(--danger); }
strong { color: var(--ink); font-weight: 600; }
progress { appearance: none; width: 52px; height: 2px; border: 0; background: var(--line); }
progress::-webkit-progress-bar { background: var(--line); }
progress::-webkit-progress-value { background: var(--trace); }
progress::-moz-progress-bar { background: var(--trace); }
</style>
