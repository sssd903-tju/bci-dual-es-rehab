<script setup lang="ts">
import { ref } from 'vue';
import { scope } from '../services/canvas';
import { fes, charge, config, live, online, validFes } from '../services/consoleStore';
const canvas = ref<HTMLCanvasElement>();
scope(canvas, (c, w, h) => {
  if (!validFes.value) return;
  const center = h / 2, amp = h * .44 * fes.current_ma / config.value!.safety.step_ma;
  const width = w * fes.width_us / 2000;
  c.strokeStyle = '#e2e8f0';
  for (let x = 0; x < w; x += w / 10 || 1)
    c.strokeRect(x, 0, 0, h);
  c.strokeStyle = online.value && live.value?.safety.active ? '#0f766e' : '#0f4c81';
  c.lineWidth = 1.8;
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
  <div class="pulse">
    <div class="row between"><b>对称双相脉冲</b><small>2 ms · 设定波形</small></div>
    <canvas ref="canvas"></canvas>
    <div class="row between">
      <small>单相电荷</small>
      <b>{{validFes ? charge.toFixed(2) : '—'}} / {{config!.safety.charge_uc}} μC</b>
    </div>
    <progress aria-label="单相电荷" :max="config!.safety.charge_uc" :value="validFes ? charge : 0"></progress>
  </div>
</template>
