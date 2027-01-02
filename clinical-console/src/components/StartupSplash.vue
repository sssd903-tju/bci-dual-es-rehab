<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from "vue";

const props = defineProps<{ ready: boolean }>();
const emit = defineEmits<{ done: [] }>();
const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
const fading = ref(false);
const timers: number[] = [];
let brandVisible = false;
let finished = false;

function dismissIfReady() {
  if (brandVisible && props.ready) fading.value = true;
}
watch(() => props.ready, dismissIfReady);

function skipPointer(event: PointerEvent) {
  // Cancel touchstart itself to suppress the tap's compatibility click after unmount.
  if (event.pointerType !== "touch" || !("ontouchstart" in window)) finish(event);
}

function finish(event?: Event) {
  event?.preventDefault();
  event?.stopImmediatePropagation();
  if (finished) return;
  finished = true;
  emit("done");
}

onMounted(() => {
  if (motion.matches) return finish();
  motion.addEventListener("change", finish);
  window.addEventListener("keydown", finish, true);
  timers.push(window.setTimeout(() => {
    brandVisible = true;
    dismissIfReady();
  }, 420));
  // Include the fade in the deadline, even if the first SSE packet never arrives.
  timers.push(window.setTimeout(() => { fading.value = true; }, 950));
  timers.push(window.setTimeout(finish, 1100));
});

onBeforeUnmount(() => {
  timers.forEach(timer => clearTimeout(timer));
  window.removeEventListener("keydown", finish, true);
  motion.removeEventListener("change", finish);
});
</script>

<template>
  <div class="startup-splash" :class="{ fading }" role="button" tabindex="0" aria-label="跳过脑机双模电刺激启动动画"
    @transitionend.self="finish" @pointerdown="skipPointer" @touchstart="finish" @click="finish" @contextmenu.prevent>
    <div class="signature">
      <div class="title">脑机双模电刺激</div>
      <div class="subtitle">中西医融合卒中康复工作台</div>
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
  transition: opacity .15s ease-out;
}
.fading { opacity: 0; }
.signature { text-align: center; pointer-events: none; animation: reveal .42s var(--ease); }
@keyframes reveal { from { opacity: 0; } }
.title { margin-bottom: 4px; color: var(--ink); font-size: var(--fs-title); font-weight: 600; letter-spacing: .1em; padding-left: .1em; }
.subtitle { color: var(--muted); font-size: var(--fs-body); letter-spacing: .12em; padding-left: .12em; }
.hint { position: absolute; bottom: 24px; color: var(--muted); font-size: var(--fs-meta); }
</style>
