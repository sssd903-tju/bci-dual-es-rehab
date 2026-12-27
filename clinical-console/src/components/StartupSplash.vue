<script setup lang="ts">
import { onBeforeUnmount, onMounted } from "vue";

const emit = defineEmits<{ done: [] }>();
const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
let timeout: number | undefined;
let finished = false;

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
  // Also dismiss if CSS animations are suppressed or cancelled.
  timeout = window.setTimeout(finish, 1800);
});

onBeforeUnmount(() => {
  clearTimeout(timeout);
  window.removeEventListener("keydown", finish, true);
  motion.removeEventListener("change", finish);
});
</script>

<template>
  <div class="startup-splash" role="button" tabindex="0" aria-label="跳过脑机双模电刺激启动动画"
    @animationend.self="finish" @pointerdown="skipPointer" @touchstart="finish" @click="finish" @contextmenu.prevent>
    <div class="signature">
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
  animation: dismiss .25s ease 1.25s forwards;
}
.signature { text-align: center; pointer-events: none; }
.title { margin-bottom: 4px; color: var(--ink); font-size: var(--fs-title); font-weight: 600; letter-spacing: .1em; padding-left: .1em; }
.subtitle { color: var(--muted); font-size: var(--fs-body); letter-spacing: .12em; padding-left: .12em; }
.progress { width: 192px; height: 4px; margin: 24px auto 0; border-radius: 4px; background: var(--line); }
.progress::before {
  content: ""; display: block; height: 100%; border-radius: inherit;
  background: var(--primary);
  transform-origin: left;
  animation: fill 1.25s ease-in-out;
}
@keyframes fill { from { transform: scaleX(0); } }
@keyframes dismiss { to { opacity: 0; } }
.hint { position: absolute; bottom: 24px; color: var(--muted); font-size: var(--fs-meta); }
</style>
