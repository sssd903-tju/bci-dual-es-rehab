<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { config, trend, percent as confidencePercent } from "../services/consoleStore";

export interface ChartPoint {
  label: string;
  timestamp: string;
  scenario: string;
  side: string;
  id: string;
  series: string;
  completion: number | null;
  ratio: number | null;
  selected?: boolean;
}
const props = defineProps<{ points?: ChartPoint[] }>();
const historyPoints = computed(() => props.points ?? []);
const timeTicks = [-15, -10, -5, 0].map(seconds => ({
  seconds,
  x: (15 + seconds) / 15 * 100 + "%",
  anchor: seconds === -15 ? "start" : seconds === 0 ? "end" : "middle",
}));
// Right-align the latest tick in the 15 s window and leave missing samples blank.
const livePath = computed(() => trend.value.map((v, i, values) => {
  if (v === null) return "";
  const command = values[i - 1] == null ? "M" : "L";
  return command + (150 - values.length + i + 1) + "," + (100 - 100 * v);
}).join(" "));
const container = ref<HTMLDivElement>();
const width = ref(760);
const height = 156;
const left = 44;
const top = 20;
const base = height - 30;
const hovered = ref<string | null>(null);
const focused = ref<string | null>(null);
const active = computed(() => hovered.value ?? focused.value);
const step = computed(() => (width.value - left - 12) / Math.max(1, historyPoints.value.length));
const ordinate = (n: number) => base - (base - top) * Math.max(0, Math.min(n, 1));
const percent = (n: number | null) => n == null ? "—" : (n * 100).toFixed(1) + "%";
const points = computed(() => historyPoints.value.map((p, index) => ({
  ...p,
  x: left + step.value * (index + .5),
  y: p.ratio === null ? null : ordinate(p.ratio),
  barTop: p.completion == null ? null : ordinate(p.completion),
})));
const selected = computed(() => active.value == null ? null : points.value.find(p => p.id === active.value));

// Break the line for missing rates or a change of protocol. Horizontal tangents prevent overshoot between measured rates.
const segments = computed(() => {
  const paths: { line: string; start: number; end: number }[] = [];
  let run: typeof paths[number] | undefined;
  let lastY = 0;
  let previousSeries = "";
  for (const { x, y, series } of points.value) {
    if (series !== previousSeries) run = undefined;
    previousSeries = series;
    if (y === null) { run = undefined; continue; }
    if (!run) {
      run = { line: `M${x},${y}`, start: x, end: x };
      paths.push(run);
    } else {
      const bend = step.value * .36;
      run.line += ` C${run.end + bend},${lastY} ${x - bend},${y} ${x},${y}`;
      run.end = x;
    }
    lastY = y;
  }
  return paths.filter(path => path.start !== path.end);
});
function clear() {
  hovered.value = focused.value = null;
}
watch(historyPoints, points => {
  hovered.value = null;
  if (!points.some(p => p.id === focused.value)) focused.value = null;
});
watch(container, (el, _, onCleanup) => {
  if (!el) return;
  const observer = new ResizeObserver(([entry]) => { width.value = Math.max(260, entry.contentRect.width); });
  observer.observe(el);
  onCleanup(() => observer.disconnect());
});
</script>

<template>
  <div v-if="!props.points" class="live-chart tabular">
    <div class="row-between">
      <h2>置信度趋势</h2>
      <small v-if="config" class="threshold">阈值 {{ confidencePercent(config.tau_mi) }} · 连续 {{ config.dwell }} 窗</small>
    </div>
    <div class="plot">
      <svg role="img" aria-label="最近 15 秒运动想象置信度">
        <g v-for="tick in timeTicks" :key="tick.seconds">
          <line :x1="tick.x" :x2="tick.x" y2="100%" stroke="var(--line)" />
          <text :x="tick.x" y="100%" dy="19" :text-anchor="tick.anchor">{{ tick.seconds }} s</text>
        </g>
        <g v-for="y in [0, 50, 100]" :key="y + '%'">
          <line :y1="y + '%'" :y2="y + '%'" x2="100%" stroke="var(--line)" />
          <text x="-8" :y="y + '%'" dy="4" text-anchor="end">{{ 100 - y }}%</text>
        </g>
        <svg viewBox="0 0 150 100" preserveAspectRatio="none">
          <path v-if="config" :d="'M0 ' + (100 - 100 * config.tau_mi) + 'h150'" stroke="var(--amber)" stroke-dasharray="5 4" />
          <path :d="livePath" fill="none" stroke="var(--success)" stroke-width="2" />
        </svg>
      </svg>
    </div>
  </div>
  <div v-else ref="container" class="chart trend-chart tabular" @keydown.esc="clear">
    <svg role="group" aria-label="试次完成度与刺激触发率趋势" :height="height" :viewBox="`0 0 ${width} ${height}`">
      <g v-for="tick in [0,.25,.5,.75,1]" :key="tick" :transform="`translate(0 ${ordinate(tick)})`">
        <line :x1="left" :x2="width - 12" stroke="var(--line)" :stroke-dasharray="tick ? '2 4' : undefined" />
        <text :x="left - 10" y="4" text-anchor="end">{{ tick * 100 }}%</text>
      </g>
      <g v-for="(p, i) in points" :key="'bar-' + p.id">
        <rect v-if="p.barTop != null" :x="p.x - Math.min(10, step * .18)" :y="p.barTop" :width="Math.min(20, step * .36)"
          :height="base - p.barTop" :fill="active === p.id ? 'var(--completion-bar-active)' : 'var(--completion-bar)'" />
        <text :x="p.x" :y="height - 8" text-anchor="middle">{{ step < 54 ? '#' + (i + 1) : p.label }}</text>
      </g>
      <path v-for="path in segments" :key="path.start" :d="path.line" stroke="var(--primary)" stroke-width="2" fill="none" />
      <line v-if="selected" :x1="selected.x" :x2="selected.x" :y1="top" :y2="base" stroke="var(--primary)" stroke-dasharray="3 3" />
      <g v-for="p in points" :key="p.id" :transform="`translate(${p.x} 0)`">
        <template v-if="p.y !== null">
          <circle v-if="active === p.id" :cy="p.y" r="10" fill="var(--primary)" fill-opacity=".13" />
          <circle :cy="p.y" :r="active === p.id ? 5 : 4" :fill="p.selected || active === p.id ? 'var(--primary)' : 'white'"
            stroke="var(--primary)" stroke-width="1.8" />
          <text v-if="p.selected && !selected" :y="p.y - 10" text-anchor="middle" class="last">{{ Math.round(p.ratio! * 100) }}%</text>
        </template>
        <rect class="chart-target" tabindex="0" role="img" :x="-step/2" :width="step" :height="height" fill="transparent"
          :aria-label="`${p.scenario} 患侧 ${p.side} ${p.timestamp}，触发率 ${percent(p.ratio)}，完成度 ${percent(p.completion)}`"
          @pointerenter="hovered = p.id" @pointerleave="hovered = null" @focus="focused = p.id; hovered = null" @blur="focused = null" />
      </g>
    </svg>
    <Transition name="tip">
      <div v-if="selected" class="reading" role="tooltip"
        :style="{ left: `clamp(0px, ${selected.x > width / 2 ? selected.x - 244 : selected.x + 16}px, 100% - 228px)` }">
        <strong>{{ selected.timestamp }}</strong>
        <div>{{ selected.scenario }} · 患侧 {{ selected.side }}</div>
        <div class="row-between rate">触发率 <b :class="{ placeholder: selected.ratio == null }">{{ percent(selected.ratio) }}</b></div>
        <div class="row-between">完成度 <b :class="{ placeholder: selected.completion == null }">{{ percent(selected.completion) }}</b></div>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.live-chart {
  display: flex;
  flex-direction: column;
  min-width: 0;
  gap: 8px;
}
.threshold { display: flex; align-items: center; gap: 8px; color: var(--muted); }
.threshold::before { content: ""; width: 20px; border-top: 1px dashed var(--amber); }
.plot { flex: 1; min-height: 0; padding: 8px 1px 24px 44px; }
.plot svg { height: 100%; }
.plot path { vector-effect: non-scaling-stroke; }
.chart { position: relative; min-width: 0; margin: 8px var(--gutter) 16px; }
svg { display: block; width: 100%; overflow: visible; }
text { fill: var(--muted); font-size: var(--fs-meta); }
.last { font-weight: 600; fill: var(--ink); }
circle, rect { transition: fill .16s var(--ease), r .16s var(--ease); }
.chart-target { cursor: crosshair; outline-offset: -2px; }
.reading {
  position: absolute; pointer-events: none; background: var(--surface); color: var(--ink-secondary);
  top: 8px; width: min(228px, 100%); padding: 12px 16px; border-radius: 4px;
  border: 1px solid var(--line-strong); font-size: var(--fs-body); line-height: 1.6;
}
.reading strong { font-size: var(--fs-meta); }
.rate b { color: var(--primary); }
.reading > div:nth-child(2) { padding-bottom: 8px; margin-bottom: 8px; border-bottom: 1px solid var(--line); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
strong, b { color: var(--ink); font-weight: 600; }
.tip-enter-active, .tip-leave-active { transition: opacity .16s var(--ease); }
.tip-enter-from, .tip-leave-to { opacity: 0; }
</style>
