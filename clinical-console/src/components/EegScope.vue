<script setup lang="ts">
import { ref, shallowRef } from 'vue';
import { Snowflake } from 'lucide-vue-next';
import { scope } from '../services/canvas';
import { config, samples } from '../services/consoleStore';
const scale = ref(50), frozen = shallowRef<number[][]>(), canvas = ref<HTMLCanvasElement>();
scope(canvas, (c, w, h) => {
  const data = frozen.value ?? samples.value;
  const dy = h / 8;
  c.lineWidth = 1;
  c.strokeStyle = '#eef2f6';
  for (let i = 1; i < 20; i++) {
    c.beginPath();
    c.moveTo(w * i / 20, 0);
    c.lineTo(w * i / 20, h);
    c.stroke();
  }
  for (let i = 0; i < 8; i++) {
    const y = (i + .5) * dy;
    c.strokeStyle = '#dbe4ed';
    c.beginPath();
    c.moveTo(0, y);
    c.lineTo(w, y);
    c.stroke();
    c.strokeStyle = [2, 4].includes(i) ? '#0f766e' : '#0f4c81';
    c.beginPath();
    data.forEach((r, k) => c.lineTo(w * (1000 - data.length + k) / 1000, y - dy * .48 * Math.max(-1, Math.min(1, r[i] / scale.value))));
    c.stroke();
  }
});
</script>

<template>
  <section class="panel scope">
    <div class="row">
      <h2>脑电波形</h2>
      <small>原始信号 · 4 s</small>
      <div class="grow"></div>
      <select aria-label="量程" v-model.number="scale">
        <option v-for="v in [50,100,200]" :value="v">±{{v}} μV</option>
      </select>
      <button @click="frozen=frozen?undefined:samples"><Snowflake/>{{frozen?'恢复':'冻结'}}</button>
    </div>
    <div class="traces">
      <div><b v-for="ch in config?.channels">{{ch}}</b></div>
      <canvas ref="canvas"></canvas>
    </div>
  </section>
</template>
