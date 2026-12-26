<script lang="ts">
export const motorCore = ["C3", "Cz", "C4"];
</script>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";

const props = defineProps<{
  channels: string[];
  samples: number[][];
  displaySfreq: number;
  windowSeconds: number;
  scale: "auto" | number;
  bad: boolean[];
  coreOnly: boolean;
}>();

const screen = ref<HTMLCanvasElement>();
// The bridge sends time-major rows. Resolve indices before filtering so the
// motor-only display still uses the original columns and electrode flags.
const lanes = computed(() => props.channels.flatMap((name, index) => {
  const motor = motorCore.includes(name);
  if (props.coreOnly && !motor) return [];
  const values = props.samples.map(row => row[index]);
  let clips = 0;
  const limit = props.scale === "auto" ? Infinity : Number(props.scale);
  let peak: number | null = null;
  for (const value of values) {
    if (!Number.isFinite(value)) continue;
    const magnitude = Math.abs(value);
    peak = Math.max(peak ?? 0, magnitude);
    if (magnitude > limit) clips++;
  }
  const tone = props.bad[index] ? "danger" : motor ? "core" : "peripheral";
  const range = props.scale === "auto" ? 1.2 * Math.max(25, peak ?? 0) : Number(props.scale);
  return { name, values, tone, peak, range, clips, motor };
}));

let pending = 0;
let observer: ResizeObserver;
let resolution: MediaQueryList;
function paint() {
  pending = 0;
  const canvas = screen.value;
  const ctx = canvas?.getContext("2d");
  if (!canvas || !ctx || !lanes.value.length) return;
  const { width, height } = canvas.getBoundingClientRect();
  if (!width || !height) return;
  const dpr = window.devicePixelRatio || 1;
  const w = Math.round(width * dpr), h = Math.round(height * dpr);
  if (canvas.width !== w) canvas.width = w;
  if (canvas.height !== h) canvas.height = h;
  ctx.setTransform(w / width, 0, 0, h / height, 0, 0);
  ctx.clearRect(0, 0, width, height);

  const style = getComputedStyle(canvas);
  const laneHeight = height / lanes.value.length;
  const snap = (v: number) => (Math.floor(v * dpr) + 0.5) / dpr;
  ctx.beginPath();
  for (let second = 0; second <= props.windowSeconds; second++) {
    const x = Math.min(width - 1 / dpr, second * width / props.windowSeconds);
    ctx.moveTo(snap(x), 0);
    ctx.lineTo(snap(x), height);
  }
  ctx.lineWidth = 1 / dpr;
  ctx.strokeStyle = style.getPropertyValue("--line");
  ctx.stroke();
  ctx.beginPath();
  for (let y = laneHeight / 2; y < height; y += laneHeight) {
    ctx.moveTo(0, snap(y));
    ctx.lineTo(width, snap(y));
  }
  ctx.stroke();

  // Short ticks mark the selected vertical limits without obscuring the trace.
  ctx.beginPath();
  for (let i = 0; i < lanes.value.length; i++) {
    for (const offset of [0.05, 0.5, 0.95]) {
      const y = snap((i + offset) * laneHeight);
      ctx.moveTo(0, y);
      ctx.lineTo(offset === 0.5 ? 8 : 4, y);
    }
  }
  ctx.strokeStyle = style.getPropertyValue("--line-strong");
  ctx.stroke();

  ctx.lineJoin = ctx.lineCap = "round";
  const dx = width / Math.max(1, props.displaySfreq * props.windowSeconds);
  lanes.value.forEach(({ values, range, tone, clips }, i) => {
    ctx.beginPath();
    ctx.lineWidth = tone === "core" ? 1.55 : 1.25;
    ctx.strokeStyle = style.getPropertyValue("--" + tone);
    let start = true;
    for (let j = 0; j < values.length; j++) {
      const value = values[j];
      if (!Number.isFinite(value)) { start = true; continue; }
      const x = width - (values.length - 1 - j) * dx;
      const y = (i + 0.5 - 0.45 * Math.max(-1, Math.min(1, value / range))) * laneHeight;
      if (start) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
      start = false;
    }
    ctx.stroke();
    if (clips) {
      ctx.fillStyle = style.getPropertyValue("--danger");
      values.forEach((value, j) => {
        if (!Number.isFinite(value) || Math.abs(value) <= range) return;
        const x = width - (values.length - 1 - j) * dx;
        const y = (i + (value > 0 ? 0.05 : 0.95)) * laneHeight;
        ctx.fillRect(Math.round(x - 2), Math.round(y - 1), 4, 2);
      });
    }
  });
}
function schedule() {
  if (!pending) pending = requestAnimationFrame(paint);
}
function monitorResolution() {
  resolution = matchMedia(`(resolution: ${window.devicePixelRatio}dppx)`);
  resolution.addEventListener("change", monitorResolution, { once: true });
  schedule();
}
watch([lanes, () => props.displaySfreq, () => props.windowSeconds], schedule, { flush: "post" });
onMounted(() => {
  observer = new ResizeObserver(schedule);
  observer.observe(screen.value!);
  monitorResolution();
});
onBeforeUnmount(() => {
  observer.disconnect();
  resolution.removeEventListener("change", monitorResolution);
  cancelAnimationFrame(pending);
});
</script>

<template>
  <div class="scope tabular" :style="{ minHeight: (lanes.length * 34 + 40) + 'px' }">
    <div class="plot">
      <canvas ref="screen" role="img" :aria-label="`脑电波形，${lanes.map(l => l.name).join('、')}，${scale === 'auto' ? '逐导自动量程' : '±' + scale + ' µV'}`" />
      <div v-for="lane in lanes" :key="lane.name" class="lane" :class="[lane.tone, { clipping: lane.clips }]"
        :title="`${lane.name} · ±${lane.range.toFixed(1)} µV${lane.tone === 'danger' ? ' · 信号异常' : ''}`">
        <strong class="channel-label" :class="{ motor: lane.motor }">
          {{ lane.name }}
          <i v-if="lane.tone === 'danger'" class="dot fault" role="img" aria-label="信号异常"></i>
        </strong>
        <span :class="{ clipped: lane.clips, placeholder: lane.peak === null }"><b v-if="lane.clips">削顶 {{ lane.clips }}</b>{{ lane.peak === null ? "—" : lane.peak.toFixed(1) }} <small v-if="lane.peak !== null">µV</small></span>
      </div>
      <div class="axis" v-if="displaySfreq > 0">
        <span v-for="i in windowSeconds + 1" :key="i">{{ i - 1 - windowSeconds }} s</span>
      </div>
    </div>
    <span v-if="!lanes.some(l => l.peak !== null)" class="standby">等待波形数据</span>
  </div>
</template>

<style scoped>
.scope {
  --core: var(--success);
  --peripheral: var(--primary);
  --left: calc(44px + var(--scope-padding));
  --right: calc(92px + var(--scope-padding));
  position: relative;
  background: var(--surface);
  color: var(--ink-secondary);
  flex: 1;
  display: flex;
  padding: 8px 0 32px;
  font-family: var(--mono);
  font-size: var(--fs-body);
  line-height: 1.4;
  font-variant-numeric: tabular-nums;
}
.plot { position: relative; flex: 1; display: flex; flex-direction: column; }
canvas { position: absolute; left: var(--left); top: 0; width: calc(100% - var(--left) - var(--right)); height: 100%; pointer-events: none; }
.lane {
  display: flex; justify-content: space-between; align-items: center;
  padding-inline: var(--scope-padding); flex: 1; min-height: 0;
}
.lane:hover { background: var(--surface-subtle); }
.clipped, .clipped small { color: var(--danger); font-weight: 600; }
.clipping { border-inline-end: 2px solid var(--danger); padding-inline-end: calc(var(--scope-padding) - 2px); }
.clipped { display: grid; grid-template-columns: auto auto; column-gap: 4px; line-height: 1.16; text-align: right; }
.clipped b { grid-column: 1 / -1; font-size: var(--fs-meta); }
.axis { position: absolute; inset: calc(100% + 4px) calc(var(--right) - 16px) auto calc(var(--left) - 16px); display: flex; justify-content: space-between; color: var(--muted); font-size: var(--fs-meta); }
.axis span { width: 32px; text-align: center; white-space: nowrap; }
small { color: var(--muted); font-size: var(--fs-meta); }
.standby {
  position: absolute; left: calc((100% + var(--left) - var(--right)) / 2); top: 50%; transform: translate(-50%, -50%);
  color: var(--muted); font-family: system-ui, sans-serif; background: var(--surface); padding: 4px 8px; white-space: nowrap;
}
</style>
