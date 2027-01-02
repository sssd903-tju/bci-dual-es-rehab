<script setup lang="ts">
import { computed, ref, shallowRef, watch } from "vue";
import EegScope, { motorCore } from "../components/EegScope.vue";
import CorticalTopoMap from "../components/CorticalTopoMap.vue";
import { config, live, online, patientId, samples } from "../services/consoleStore";

const scaleModes = ["auto", 50, 100, 150, 200] as const;
const waveScaleMode = ref<typeof scaleModes[number]>(50);
const coreOnly = ref(false);
const frozen = shallowRef<{ samples: number[][]; end: number; bad: boolean[] }>();
// Freeze the display only. The stream, interlock and impedance readings stay live.
function toggleFreeze() {
  const { end, bad } = live.value!.eeg;
  frozen.value = frozen.value ? undefined : { samples: samples.value, end, bad };
}
watch([patientId, () => live.value?.session_id], () => { frozen.value = undefined; });
watch(() => live.value?.eeg.end, (end, prev) => {
  if (end != null && prev != null && end < prev) frozen.value = undefined;
});

const signal = computed(() => online.value ? live.value?.eeg : undefined);
const quality = computed(() => {
  if (!signal.value) return { tone: "warn", text: "信号桥离线" };
  if (!signal.value.samples.length) return { tone: "warn", text: "等待采样" };
  if (live.value?.paused) return { tone: "warn", text: "采样暂停" };
  return signal.value.quality
    ? { tone: "ok", text: "质量合格" }
    : { tone: "fault", text: "判决阻断" };
});
const channels = computed(() => config.value!.channels.map((name, i) => {
  const impedance = signal.value?.impedance[i];
  const bad = signal.value?.bad[i];
  return {
    name, motor: motorCore.includes(name),
    impedance: impedance == null ? "—" : impedance.toFixed(1),
    grade: bad ? "异常" : bad == null || impedance == null ? "待测" : "正常",
  };
}));
</script>

<template>
  <header class="page-heading">
    <h1 class="page-title">信号监测</h1>
    <div class="row compact-toolbar">
      <span class="status-text" role="status" :class="quality.tone">
        <i class="dot" :class="quality.tone"></i>{{ quality.text }}
      </span>
      <button class="btn" :disabled="!frozen && (!online || !samples.length)" :aria-pressed="!!frozen" @click="toggleFreeze">
        {{ frozen ? "恢复波形" : "冻结波形" }}
      </button>
    </div>
  </header>

  <div class="signal-monitor">
    <section class="wave-panel">
      <div class="scope-toolbar compact-toolbar">
        <div class="wave-header">
          <h2 class="section-title">{{ frozen ? "冻结波形" : "脑电波形" }}</h2>
          <button class="core-toggle" :aria-pressed="coreOnly" :title="motorCore.join(' · ')" @click="coreOnly = !coreOnly">
            仅运动区
            <span class="switch-track" :class="{ on: coreOnly }"><span class="switch-thumb"></span></span>
          </button>
          <div class="range-row">
            <div class="segmented" role="group" aria-label="波形量程">
              <button v-for="mode in scaleModes" :key="mode"
                :class="{ active: waveScaleMode === mode }" :aria-pressed="waveScaleMode === mode"
                @click="waveScaleMode = mode">{{ mode === 'auto' ? '自动' : '±' + mode }}</button>
            </div>
            <span>µV</span>
          </div>
        </div>
        <div class="quality-strip tabular" aria-label="实时信号质量">
          <span>{{ signal?.samples.length ? channels.filter(ch => ch.grade === '正常').length : "—" }} / {{ channels.length }} 导联正常</span>
          <span>刺激伪迹消隐 {{ signal?.blank ?? "—" }} 个采样点</span>
          <span>{{ config!.fs }} Hz</span>
        </div>
        <div class="wave-meta">
          <span>原始信号 · 4 s</span>
          <span class="peak-label">{{ waveScaleMode === "auto" ? "逐导自动量程 · " : "" }}峰值</span>
        </div>
      </div>
      <div class="scope-viewport">
        <EegScope :channels="config!.channels" :core-only="coreOnly" :window-seconds="4" :display-sfreq="config!.fs"
          :samples="frozen?.samples ?? samples" :end="frozen?.end ?? live?.eeg.end ?? 0"
          :frozen="!!frozen" :online="online" :paused="!!live?.paused"
          :scale="waveScaleMode" :bad="frozen?.bad ?? live?.eeg.bad ?? []" />
      </div>
    </section>

    <aside class="scalp-panel tabular" aria-label="皮层地形图与导联阻抗">
      <CorticalTopoMap v-if="online" />
      <div v-else class="map-offline">等待信号桥连接</div>
      <div class="section-header">
        <h2>导联与阻抗</h2>
        <span class="status-text">上限 {{ config!.impedance_kohm }} kΩ</span>
      </div>
      <div class="channel-table" role="group" aria-label="各导联阻抗及状态">
        <div v-for="index in 2" :key="index" class="channel-row column-head">
          <span>导联</span><span>阻抗 kΩ</span><span>状态</span>
        </div>
        <div v-for="ch in channels" :key="ch.name" class="channel-row reading">
          <strong class="channel-label" :class="{ motor: ch.motor }">{{ ch.name }}</strong>
          <span :class="{ placeholder: ch.impedance === '—' }">{{ ch.impedance }}</span>
          <span :class="{ abnormal: ch.grade === '异常', placeholder: ch.grade === '待测' }">{{ ch.grade }}</span>
        </div>
      </div>
    </aside>
  </div>
</template>

<style scoped>
.signal-monitor {
  --scope-padding: var(--gutter);
  container: monitor / size;
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: minmax(0, 1fr) clamp(352px, 37%, 420px);
  grid-template-rows: minmax(0, 1fr);
}
.wave-panel, .scope-viewport, .scalp-panel { display: flex; flex-direction: column; min-width: 0; }
.wave-panel { overflow-y: auto; }
.scope-viewport { flex: 1; min-height: 200px; overflow-y: auto; }
.scope-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 16px;
  padding: 16px var(--scope-padding) 12px;
  border-bottom: 1px solid var(--line);
}
.wave-header, .quality-strip, .wave-meta { flex-basis: 100%; }
.wave-header, .core-toggle, .range-row, .wave-meta, .quality-strip {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
.wave-header { margin-bottom: 4px; }
.core-toggle, .range-row { color: var(--ink-secondary); gap: 8px; }
.core-toggle { cursor: pointer; border: none; background: none; height: 36px; padding: 0; margin-left: auto; }
.core-toggle[aria-pressed=true] { color: var(--primary); }
.range-row { flex: 1 0 248px; max-width: 352px; font-size: var(--fs-meta); }
.range-row .segmented { flex: 1; }
.range-row .segmented button { padding-inline: 4px; }
.quality-strip { color: var(--ink-secondary); gap: 4px 0; }
.quality-strip span + span::before { content: "·"; margin: 0 8px; color: var(--muted); }
.wave-meta { color: var(--muted); font-size: var(--fs-meta); margin: 0; }
.peak-label { margin-left: auto; }

.scalp-panel {
  border-left: 1px solid var(--line);
  overflow-y: auto;
  padding: 16px 12px 20px;
}
.scalp, .map-offline { flex: 1 1 400px; min-height: 268px; }
.map-offline { display: grid; place-items: center; color: var(--muted); }
.scalp-panel .section-header { margin: 16px 4px 12px; }
.reading strong { font-family: var(--mono); }
.abnormal { color: var(--danger); font-weight: 600; }
.channel-table {
  --header: 36px;
  --row-min: 30px;
  display: grid;
  min-height: calc(var(--header) + 4 * var(--row-min) + 1px);
  flex: 1 1 210px;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  grid-template-rows: var(--header);
  grid-auto-rows: minmax(var(--row-min), 1fr);
  column-gap: 8px;
  border-top: 1px solid var(--line);
  overflow-y: auto;
  scroll-snap-type: y proximity;
  scroll-padding-top: var(--header);
}
.channel-row {
  display: grid;
  grid-template-columns: 1fr 1.5fr 1fr;
  column-gap: 4px;
  align-items: center;
  padding: 0 6px 0 8px;
  border: 0;
  border-bottom: 1px solid var(--line);
  font-size: var(--fs-body);
  text-align: right;
  white-space: nowrap;
}
.channel-row > :first-child { text-align: left; }
.column-head { position: sticky; top: 0; z-index: 1; color: var(--muted); background: var(--surface-subtle); }
.reading { appearance: none; color: var(--ink); background: var(--surface); scroll-snap-align: start; }
/* Make room for the shared session controls without shrinking the scalp. */
@container monitor (max-height: 740px) {
  .scalp-panel { padding-top: 12px; }
  .scalp-panel .section-header { min-height: 24px; margin-block: 12px; }
  .channel-table { --header: 28px; --row-min: 22px; }
}
@container monitor (max-height: 596px) {
  .scope-toolbar { row-gap: 4px; padding-block: 12px 8px; }
  .wave-header { margin-bottom: 0; }
  .scalp-panel { padding-block: 6px 16px; }
  .channel-table { --header: 24px; --row-min: 20px; }
  .channel-row { line-height: 1.4; }
}
@media (max-width: 1320px) {
  .signal-monitor { --scope-padding: 16px; }
}
</style>
