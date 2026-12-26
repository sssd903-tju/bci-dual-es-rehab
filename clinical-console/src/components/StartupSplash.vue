<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from "vue";
import { smooth } from "./splashCanvas";
import { createBrainHand, orbitEnd } from "./splashBrainHand";
import brandLogo from "../assets/brain-pulse.svg";

const emit = defineEmits<{ done: [] }>();
const overlay = ref<HTMLDivElement>();
const canvas = ref<HTMLCanvasElement>();
const mark = ref<HTMLDivElement>();
const logoImage = ref<HTMLImageElement>();

const fillTime = 1.90;
const end = 2.25;
const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
let frame = 0;
let started = 0;
let finished = false;
let paintedFinal = false;
let resize: ResizeObserver | undefined;
let draw: ((time: number) => void) | undefined;

function skipPointer(event: PointerEvent) {
  // Cancel touchstart itself to suppress the tap's compatibility click after unmount.
  if (event.pointerType !== "touch" || !("ontouchstart" in window)) finish(event);
}

function finish(event?: Event) {
  event?.preventDefault();
  event?.stopImmediatePropagation();
  if (finished) return;
  finished = true;
  cancelAnimationFrame(frame);
  emit("done");
}

function prepare(logo: HTMLImageElement) {
  const layer = canvas.value!;
  const ctx = layer.getContext("2d");
  if (!ctx) return finish();
  const paint = createBrainHand(logo);
  let width: number, height: number, side: number;
  const fit = () => {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    paintedFinal = false;
    width = layer.clientWidth;
    height = layer.clientHeight;
    side = mark.value!.clientWidth;
    layer.width = Math.round(width * dpr);
    layer.height = Math.round(height * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, layer.width / 2, layer.height / 2);
  };
  fit();
  resize = new ResizeObserver(fit);
  resize.observe(layer);
  draw = time => {
    ctx.clearRect(-width / 2, -height / 2, width, height);
    paint(ctx, time, side);
  };
}

function animate(now: number) {
  if (finished || !overlay.value) return;
  const t = Math.max(0, (now - started) / 1000);
  if (t >= end) return finish();
  const style = overlay.value.style;
  style.setProperty("--progress", String(Math.min(1, t / fillTime)));
  style.opacity = String(1 - smooth(fillTime, end, t));
  if (t < orbitEnd || !paintedFinal) draw?.(Math.min(t, orbitEnd));
  paintedFinal = t >= orbitEnd;
  frame = requestAnimationFrame(animate);
}

function start() {
  const logo = logoImage.value;
  if (finished || !logo) return;
  if (!logo.naturalWidth) return finish();
  // A missing canvas feature must never strand the console behind the overlay.
  try {
    prepare(logo);
    if (finished) return;
  } catch (error) {
    console.warn("Startup splash unavailable", error);
    return finish();
  }
  started = performance.now();
  animate(started);
}

function motionChanged() {
  if (motion.matches) finish();
}

onMounted(() => {
  if (motion.matches) return finish();
  motion.addEventListener("change", motionChanged);
  window.addEventListener("keydown", finish, true);
  const logo = logoImage.value!;
  if (logo.complete) start();
  else {
    logo.onload = start;
    logo.onerror = () => finish();
  }
});

onBeforeUnmount(() => {
  finished = true;
  cancelAnimationFrame(frame);
  resize?.disconnect();
  window.removeEventListener("keydown", finish, true);
  motion.removeEventListener("change", motionChanged);
});
</script>

<template>
  <div ref="overlay" class="startup-splash" role="button" tabindex="0" aria-label="跳过脑机双模电刺激启动动画"
    @pointerdown="skipPointer" @touchstart="finish" @click="finish" @contextmenu.prevent>
    <div class="signature">
      <div ref="mark" class="mark" aria-hidden="true">
        <img ref="logoImage" :src="brandLogo" alt="" hidden />
        <canvas ref="canvas" />
      </div>
      <div class="title">脑机双模电刺激</div>
      <div class="subtitle">中西医融合卒中康复工作台</div>
      <div class="progress" aria-hidden="true"></div>
    </div>
    <div class="hint">轻触或按任意键跳过</div>
  </div>
</template>

<style scoped>
.startup-splash {
  position: fixed;
  inset: 0;
  z-index: 9999;
  display: grid;
  place-items: center;
  overflow: hidden;
  background: var(--surface);
  touch-action: none;
  user-select: none;
}
canvas {
  position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%);
  width: 168px; height: 168px; pointer-events: none;
}
.signature { position: relative; text-align: center; pointer-events: none; }
.mark { position: relative; width: 124px; height: 124px; margin: auto; }
.title, .subtitle, .progress { position: relative; }
.title { margin: 16px 0 4px; color: var(--ink); font-size: var(--fs-title); font-weight: 600; letter-spacing: .1em; padding-left: .1em; }
.subtitle { color: var(--muted); font-size: var(--fs-body); letter-spacing: .12em; padding-left: .12em; }
.progress { width: 192px; height: 4px; margin: 24px auto 0; border-radius: 4px; background: var(--line); }
.progress::before {
  content: ""; display: block; height: 100%; border-radius: inherit;
  background: var(--primary);
  transform-origin: left; transform: scaleX(var(--progress, 0));
}
.hint { position: absolute; bottom: 24px; color: var(--muted); font-size: var(--fs-meta); }
</style>
