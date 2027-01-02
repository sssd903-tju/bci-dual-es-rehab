<script lang="ts">
export const motorCore = ["C3", "Cz", "C4"];
</script>

<script setup lang="ts">
import {
  computed, onActivated, onBeforeUnmount, onDeactivated, onMounted, ref, shallowReactive, watch,
} from "vue";
import { playout, sampleAt } from "../services/scopes";

const props = defineProps<{
  channels: string[];
  samples: number[][];
  end: number;
  online: boolean;
  paused: boolean;
  frozen: boolean;
  displaySfreq: number;
  windowSeconds: number;
  scale: "auto" | number;
  bad: boolean[];
  coreOnly: boolean;
}>();

const screen = ref<HTMLCanvasElement>();
// Column indices refer to the original time-major FIFO even in the three-lead view.
const lanes = computed(() => props.channels.flatMap((name, index) => {
  const motor = motorCore.includes(name);
  if (props.coreOnly && !motor) return [];
  return shallowReactive({ name, index, motor, clips: 0, peak: null as number | null, range: 0 });
}));

// Only dimensions, channel layout or scale can invalidate the static grid.
const grid = document.createElement("canvas");
let gridKey = "";
let width = 0, height = 0;
let colors: { motor: string; signal: string; idle: string; danger: string; gap: string };
function rebuildGrid() {
  const canvas = screen.value;
  if (!active || !canvas || !lanes.value.length) return;
  ({ width, height } = canvas.getBoundingClientRect());
  if (!width || !height) return;
  const dpr = window.devicePixelRatio || 1;
  const key = [width, height, dpr, lanes.value.length, props.windowSeconds, props.scale].join("/");
  if (gridKey === key) return;
  gridKey = key;
  canvas.width = grid.width = Math.round(width * dpr);
  canvas.height = grid.height = Math.round(height * dpr);
  const ctx = grid.getContext("2d")!;
  ctx.setTransform(grid.width / width, 0, 0, grid.height / height, 0, 0);
  const style = getComputedStyle(canvas);
  const color = (name: string) => style.getPropertyValue("--" + name);
  colors = { motor: color("primary"), signal: color("success"), idle: color("channel-ink"),
    danger: color("danger"), gap: color("muted") };

  const laneHeight = height / lanes.value.length;
  const snap = (v: number) => (Math.floor(v * dpr) + 0.5) / dpr;
  ctx.lineWidth = 1 / dpr;
  ctx.strokeStyle = color("line");
  ctx.beginPath();
  for (let second = 0; second <= props.windowSeconds; second++) {
    const x = snap(Math.min(width - 1 / dpr, second * width / props.windowSeconds));
    ctx.moveTo(x, 0);
    ctx.lineTo(x, height);
  }
  for (let i = 0; i < lanes.value.length; i++) {
    const y = snap((i + 0.5) * laneHeight);
    ctx.moveTo(0, y);
    ctx.lineTo(width, y);
  }
  ctx.stroke();
  ctx.strokeStyle = color("line-strong");
  ctx.beginPath();
  for (let i = 0; i < lanes.value.length; i++) {
    for (const offset of [0.05, 0.5, 0.95]) {
      const y = snap((i + offset) * laneHeight);
      ctx.moveTo(0, y);
      ctx.lineTo(offset === 0.5 ? 8 : 4, y);
    }
  }
  ctx.stroke();
  paint();
}

let head = 0;
function paint() {
  const ctx = screen.value?.getContext("2d");
  if (!active || !ctx || !width || !height || !lanes.value.length) return;
  ctx.setTransform(grid.width / width, 0, 0, grid.height / height, 0, 0);
  ctx.clearRect(0, 0, width, height);
  ctx.drawImage(grid, 0, 0, width, height);
  ctx.lineJoin = ctx.lineCap = "round";
  ctx.fillStyle = colors.danger;

  const rows = props.samples;
  const span = props.windowSeconds * props.displaySfreq;
  const dx = width / span;
  // end is exclusive. Use fractional x positions for sub-sample scrolling.
  const right = rows.length - 1 + head - props.end;
  const left = right - span;
  const first = Math.max(0, Math.floor(left)), last = Math.ceil(right);
  const laneHeight = height / lanes.value.length;
  const limit = props.scale === "auto" ? Infinity : props.scale;
  const live = props.online && !props.paused && !props.frozen;
  lanes.value.forEach((lane, i) => {
    const { index, motor } = lane;
    // Peaks, clipping counts and automatic ranges belong to the *visible*
    // samples only. Never include the playout buffer ahead of the cursor.
    let peak: number | null = null, clips = 0;
    for (let j = Math.max(0, Math.ceil(left)); j <= right && j < rows.length; j++) {
      const magnitude = Math.abs(rows[j][index]);
      if (!Number.isFinite(magnitude)) continue;
      peak = Math.max(peak ?? 0, magnitude);
      if (magnitude > limit) clips++;
    }
    lane.peak = peak;
    lane.clips = clips;
    const range = props.scale === "auto" ? 1.2 * Math.max(25, peak ?? 0) : limit;
    lane.range = range;

    const middle = (i + 0.5) * laneHeight;
    const half = 0.45 * laneHeight;
    ctx.beginPath();
    ctx.lineWidth = motor ? 1.5 : 1.25;
    ctx.strokeStyle = props.bad[index] ? colors.danger : motor ? colors.motor : live ? colors.signal : colors.idle;
    let connected = false;
    let gaps: Path2D | undefined, gapStart: number | undefined;
    for (let j = first; j <= last; j++) {
      const x = (j - left) * dx;
      const value = rows[j]?.[index];
      if (!Number.isFinite(value)) {
        gapStart ??= x;
        connected = false;
        continue;
      }
      if (gapStart !== undefined) {
        gaps ??= new Path2D();
        gaps.moveTo(gapStart, middle);
        gaps.lineTo(x, middle);
        gapStart = undefined;
      }
      const y = middle - half * Math.max(-1, Math.min(1, value / range));
      if (connected) ctx.lineTo(x, y);
      else ctx.moveTo(x, y);
      if (Math.abs(value) > range) ctx.fillRect(Math.round(x - 2), Math.round(y - 1), 4, 2);
      connected = true;
    }
    ctx.stroke();
    if (gapStart !== undefined) {
      gaps ??= new Path2D();
      gaps.moveTo(gapStart, middle);
      gaps.lineTo(width, middle);
    }
    if (gaps) {
      ctx.lineWidth = 1;
      ctx.strokeStyle = colors.gap;
      ctx.setLineDash([3, 4]);
      ctx.stroke(gaps);
      ctx.setLineDash([]);
    }
  });
}

let active = false;
let pending = 0;
let clock: ReturnType<typeof playout> | undefined;
let observer: ResizeObserver;
let resolution: MediaQueryList;

function frame(now: number) {
  pending = 0;
  if (!active || !clock) return;
  head = sampleAt(clock, now);
  paint();
  if (head < clock.limit) pending = requestAnimationFrame(frame);
}
function stop() {
  cancelAnimationFrame(pending);
  pending = 0;
  clock = undefined;
}
function sync() {
  if (!active) return;
  if (props.frozen || props.paused || !props.samples.length) {
    stop();
    if (!props.frozen) head = props.end;
    paint();
    return;
  }
  clock = playout(props.end, props.displaySfreq, performance.now(), clock);
  if (!pending) {
    head = clock.start;
    pending = requestAnimationFrame(frame);
  }
}
function monitorResolution() {
  resolution = matchMedia(`(resolution: ${window.devicePixelRatio}dppx)`);
  resolution.addEventListener("change", monitorResolution, { once: true });
  rebuildGrid();
}
function activate() {
  if (active) return;
  active = true;
  observer = new ResizeObserver(rebuildGrid);
  observer.observe(screen.value!);
  sync();
  monitorResolution();
}
function deactivate() {
  active = false;
  stop();
  observer.disconnect();
  resolution.removeEventListener("change", monitorResolution);
}
watch([() => props.samples, () => props.frozen, () => props.paused, () => props.displaySfreq], sync);
watch([() => lanes.value.length, () => props.windowSeconds, () => props.scale], rebuildGrid, { flush: "post" });
watch([lanes, () => props.bad, () => props.online], () => {
  if (active && !pending) paint();
});
onMounted(activate);
onActivated(activate);
onDeactivated(deactivate);
onBeforeUnmount(deactivate);
</script>

<template>
  <div class="scope tabular" :style="{ minHeight: (lanes.length * 34 + 40) + 'px' }">
    <div class="plot">
      <canvas ref="screen" role="img" :aria-label="`脑电波形，${lanes.map(l => l.name).join('、')}，${scale === 'auto' ? '逐导自动量程' : '±' + scale + ' µV'}`" />
      <div v-for="lane in lanes" :key="lane.name" class="lane" :class="{ clipping: lane.clips }"
        :title="`${lane.name} · ±${lane.range.toFixed(1)} µV${bad[lane.index] ? ' · 信号异常' : ''}`">
        <strong class="channel-label" :class="{ motor: lane.motor }">
          {{ lane.name }}
          <i v-if="bad[lane.index]" class="dot fault" role="img" aria-label="信号异常"></i>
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
