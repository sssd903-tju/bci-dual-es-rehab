<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue';
import { Play, FileText } from 'lucide-vue-next';
import Hand3DStage from '../components/Hand3DStage.vue';
import StimWaveformScope from '../components/StimWaveformScope.vue';
import TrendChart from '../components/TrendChart.vue';
import TrialTimingBar from '../components/TrialTimingBar.vue';
import {
  config, live, online, gestureId, gestures, gesture, patient, calibration, percent, sampleTime,
  phaseName, plan, fes, choose, control, locked, showReport, validTiming, canStart
} from '../services/consoleStore';

const s = computed(() => live.value!);
const current = computed(() => s.value.patient_id === patient.value?.patient_id);
const phase = computed(() => current.value ? s.value.phase : 'idle');
const tone = computed(() => !online.value ? 'fault' : s.value.paused ? 'warn' : s.value.running ? 'ok' : '');
const monitoring = ref(s.value.running || phase.value === 'complete');
// Switch once on session entry. Later snapshots and pause/resume respect the operator's choice.
watch(() => s.value.running ? s.value.session_id : null, id => {
  if (id) monitoring.value = true;
});

// A numeric step mismatch can still require the browser's own validation message.
async function revealInvalidField(event: Event) {
  if (!monitoring.value || !(event.target instanceof HTMLInputElement)) return;
  event.preventDefault();
  monitoring.value = false;
  await nextTick();
  event.target.reportValidity();
}

const params = computed(() => [
  { key: 'current_ma', name: '电流', unit: 'mA', step: .1, min: .1, max: Math.min(config.value!.safety.current_ma, config.value!.safety.step_ma) },
  { key: 'width_us', name: '脉宽', unit: 'μs', step: 1, min: 1, max: config.value!.safety.width_us },
  { key: 'frequency_hz', name: '频率', unit: 'Hz', step: 1, min: 1, max: config.value!.safety.frequency_hz }
] as const);
// Durations follow the five phases in SessionEngine.TRIAL, in seconds.
const phases = [
  { title: '静息', seconds: 1 }, { title: '提示', seconds: .8 }, { title: '想象', seconds: 2 },
  { title: '反馈', seconds: 1 }, { title: '间隔', seconds: .8 }
];
const trialSeconds = phases.reduce((sum, p) => sum + p.seconds, 0);
const duration = computed(() => validTiming.value
  ? (plan.pre_seconds + plan.post_seconds + plan.trials * trialSeconds).toFixed(1) + ' s' : '—');

// Keep completed measurements tied to the accepted plan, independent of the next draft.
const sessionPlan = computed(() => current.value ? s.value.plan ?? undefined : undefined);
const timing = computed(() => sessionPlan.value ?? plan);
const blocks = computed(() => [
  { label: 'EEG0 静息基线', detail: timing.value.pre_seconds + ' s' },
  { label: 'MI-FES 运动想象与反馈', detail: timing.value.trials + ' 次' },
  { label: 'EEG1 提取检查窗', detail: timing.value.post_seconds + ' s' }
]);
const activeBlock = computed(() => {
  if (!s.value.running) return -1;
  if (phase.value === 'pre_resting') return 0;
  if (phase.value === 'post_resting') return 2;
  return 1;
});
const mi = computed(() => online.value && current.value ? s.value.mi : undefined);
const decoder = computed(() => sessionPlan.value?.decoder ?? (calibration.value.stats ? 'CSP + LDA' : 'ERD'));
const events = computed(() => current.value ? [...s.value.events].reverse() : []);
</script>

<template>
  <header class="page-heading">
    <div class="row heading-modes">
      <h1 class="page-title">在线训练</h1>
      <div class="mode-switch" role="group" aria-label="训练视图">
        <button :aria-pressed="!monitoring" @click="monitoring = false">方案配置</button>
        <button :aria-pressed="monitoring" @click="monitoring = true">实时监护</button>
      </div>
    </div>
    <div class="row session-status">
      <span class="status-text" :class="tone" role="status">
        <i class="dot" :class="tone"></i>
        {{ !online ? '信号中断' : s.paused ? '已暂停' : phaseName[phase] }}
      </span>
      <span v-if="s.running && online">当前阶段剩余 {{ (s.remaining / 10).toFixed(1) }} s</span>
      <template v-if="!s.running">
        <button v-if="monitoring && phase === 'complete'" class="btn btn-primary"
          :disabled="locked" @click="showReport(s.session_id)">
          <FileText :size="15" />查看 EEG1 报告
        </button>
        <button v-else class="btn btn-primary" form="training-plan" type="submit" :disabled="!canStart">
          <Play :size="15" />开始训练
        </button>
      </template>
    </div>
  </header>

  <div v-if="monitoring" class="phase-strip" aria-label="训练流程">
    <div v-for="(block, i) in blocks" :key="block.label" :aria-current="activeBlock === i ? 'step' : undefined"
      :class="{ done: phase === 'complete' || i < activeBlock }">
      {{ block.label }} <small>{{ block.detail }}</small>
    </div>
    <progress :max="s.total || 1" :value="current ? s.elapsed : 0" aria-label="训练进度" />
  </div>

  <div class="workflow-grid training" :class="{ monitoring }">
    <!-- Keep native form validation and the preview's WebGL context across mode changes. -->
    <form v-show="!monitoring" id="training-plan" @submit.prevent="control('start')" @invalid.capture="revealInvalidField">
      <fieldset :disabled="locked">
        <section aria-labelledby="target-title">
          <h2 id="target-title">目标手势</h2>
          <div class="gesture-options" role="radiogroup" aria-labelledby="target-title">
            <label v-for="g in gestures" :key="g.id" :title="g.name + ' · ' + g.muscle">
              <input type="radio" name="gesture" :value="g.id" :checked="gestureId === g.id" @click="choose(g.id)" />
              <span>{{ g.name.split('（')[0] }}</span>
              <small>CH{{ g.channel }} {{ g.muscle.replace(/ [A-Z/]+$/, '').replace(' + ', '+') }}</small>
            </label>
          </div>
        </section>
        <section>
          <h2>训练处方</h2>
          <div class="plan-fields">
            <label>训练方案
              <select id="arm" class="select" v-model="plan.protocol_arm">
                <option value="arm_a_active">A 组 · 主动训练</option>
                <option value="arm_c_block1_active">C 组 · 主动首段</option>
              </select>
            </label>
            <label>基线时长 (s)<input class="input" v-model.number="plan.pre_seconds" type="number" min="1" max="180" required /></label>
            <label>试次数<input class="input" v-model.number="plan.trials" type="number" min="1" max="100" required /></label>
            <label>提取时长 (s)<input class="input" v-model.number="plan.post_seconds" type="number" min="1" max="180" required /></label>
          </div>
        </section>
        <section>
          <div class="section-header">
            <h2>FES 刺激参数</h2>
            <small>起始上限 {{ params[0].max }} mA</small>
          </div>
          <div class="stimulation">
            <div v-for="p in params" class="param" :key="p.key">
              <label :for="p.key">{{ p.name }}</label>
              <input type="range" :min="p.min" :max="p.max" :step="p.step" v-model.number="fes[p.key]" :aria-label="p.name"
                :style="{ '--fill': (fes[p.key] - p.min) / (p.max - p.min) * 100 + '%' }" />
              <input class="input" type="number" :id="p.key" :min="p.min" :max="p.max" :step="p.step"
                v-model.number="fes[p.key]" required />
              <small>{{ p.unit }}</small>
            </div>
          </div>
          <StimWaveformScope v-if="!monitoring" />
        </section>
      </fieldset>
      <TrialTimingBar :phases="phases" :trial-seconds="trialSeconds" />
    </form>

    <section class="hand-column">
      <Hand3DStage :session="monitoring ? sessionPlan : undefined" v-slot="{ target, handName }">
        <template v-if="monitoring">
          <h2>{{ target?.name.split('（')[0] }}</h2>
          <small>{{ handName }} · CH{{ target?.channel }}</small>
        </template>
        <h2 v-else>手势预览</h2>
      </Hand3DStage>
      <StimWaveformScope v-if="monitoring" class="live-waveform" live :command="sessionPlan?.fes" />
      <dl v-else class="preview-caption">
        <div>
          <dt>当前患者</dt>
          <dd v-if="patient">{{ patient.name }} · {{ patient.affected_side === 'left' ? '左侧' : '右侧' }}</dd>
          <dd v-else>—</dd>
        </div>
        <div><dt>预计时长</dt><dd>{{ duration }}</dd></div>
        <div><dt>目标通道</dt><dd v-if="gesture">CH{{ gesture.channel }} · {{ gesture.muscle }}</dd><dd v-else>—</dd></div>
      </dl>
    </section>

    <div v-if="monitoring" class="monitor-column">
      <dl class="readouts" aria-label="意图解码">
        <div>
          <dt>意图置信度</dt>
          <dd>
            <strong class="confidence">{{ mi?.valid ? percent(mi.confidence) : '—' }}</strong>
            <div class="threshold-bar" aria-hidden="true">
              <span :style="{ width: mi?.valid ? (mi.confidence * 100) + '%' : '0%' }"></span>
              <i :style="{ left: (config!.tau_mi * 100) + '%' }"></i>
            </div>
          </dd>
        </div>
        <div>
          <dt>对侧 ERD</dt>
          <dd>
            <strong>{{ mi?.valid ? mi.erd_db.toFixed(1) : '—' }} <small>dB</small></strong>
            <small>{{ (sessionPlan?.affected_side ?? patient?.affected_side) === 'left' ? 'C4' : 'C3' }} · {{ decoder }}</small>
          </dd>
        </div>
        <div>
          <dt>驻留 / 触发</dt>
          <dd>
            <strong>{{ mi?.dwell ?? '—' }} <small>窗</small></strong>
            <small>已触发 {{ current ? s.hits : 0 }} / {{ timing.trials }} 次</small>
          </dd>
        </div>
      </dl>
      <TrendChart />
      <section class="event-log">
        <div class="section-header"><h2>事件日志</h2><small>采样时钟</small></div>
        <ol v-if="events.length" class="event-list">
          <li v-for="(e, i) in events" :key="i">
            <span>{{ sampleTime(e.sample, config!.fs) }}</span>
            {{ e.label }}
            <small v-if="e.trial">第 {{ e.trial }} 次</small>
          </li>
        </ol>
        <small v-else>暂无事件</small>
      </section>
    </div>
  </div>
</template>

<style scoped>
.page-heading { padding-block: 0; }
.heading-modes { gap: 28px; align-self: stretch; }
.mode-switch { display: flex; gap: 4px; align-self: stretch; }
.mode-switch button {
  padding: 2px 16px 0;
  border: 0;
  border-bottom: 2px solid transparent;
  background: transparent;
  color: var(--ink-secondary);
}
.mode-switch button:hover { color: var(--primary); }
.mode-switch button[aria-pressed=true] { border-color: var(--primary); color: var(--primary); font-weight: 600; }
.mode-switch button:focus-visible { outline-offset: -4px; }
.session-status { gap: 16px; color: var(--ink-secondary); }

.training { grid-template-columns: minmax(0, 1.15fr) minmax(320px, .85fr); max-width: 1440px; }
.training > * {
  min-width: 0;
  overflow: auto;
  padding: var(--space) var(--gutter) 20px;
  --space: clamp(12px, 3cqh, 24px);
}
.training small, dt { color: var(--muted); }
dl, dd { margin: 0; }
.hand-column, .monitor-column { display: grid; }
.hand-column {
  grid-template-rows: minmax(230px, 1fr) auto;
  gap: var(--space);
  border-left: 1px solid var(--line);
}
.preview-caption { display: grid; grid-template-columns: 1fr auto; gap: 12px 20px; }
.preview-caption > div { display: flex; gap: 12px; }
.preview-caption > div:last-child { grid-column: 1 / -1; }
.preview-caption dt { flex: none; }
.preview-caption dd { overflow-wrap: anywhere; font-weight: 500; }

/* The prescription scrolls independently, keeping the preview and header in view. */
#training-plan {
  --section-space: clamp(8px, 6cqh - 26px, 24px);
  --section-gap: clamp(6px, 3cqh - 10px, 14px);
  --control-height: clamp(28px, 4cqh + 5px, 36px);
}
fieldset { min-width: 0; padding: 0; border: 0; margin: 0; }
fieldset section { display: grid; gap: var(--section-gap); }
fieldset section + section, .timing {
  margin-top: var(--section-space);
  border-top: 1px solid var(--line);
  padding-top: var(--section-space);
}
.gesture-options {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: clamp(6px, 1.25cqh, 10px);
}
.gesture-options label {
  position: relative;
  display: grid;
  gap: 2px;
  padding: clamp(4px, 3cqh - 13px, 12px) 8px;
  border: 1px solid var(--line);
  border-radius: 4px;
  background: var(--surface);
  font-weight: 500;
}
.gesture-options small { font-weight: 400; }
.gesture-options input { position: absolute; inset: 0; width: 100%; height: 100%; margin: 0; opacity: 0; }
.gesture-options input:enabled { cursor: pointer; }
.gesture-options label:has(:enabled):hover { border-color: var(--primary); }
.gesture-options label:has(:focus-visible) { outline: 2px solid var(--primary); outline-offset: 2px; }
.gesture-options label:has(:checked) {
  color: var(--primary);
  background: var(--primary-soft);
  border-color: var(--primary);
  font-weight: 600;
}
.gesture-options label:has(:disabled:not(:checked)) { color: var(--muted); }
.plan-fields { display: grid; grid-template-columns: minmax(144px, 1.5fr) repeat(3, minmax(0, 1fr)); gap: 12px; }
.plan-fields label { display: grid; gap: 4px; color: var(--ink-secondary); }
.input, .select { height: var(--control-height); }
.stimulation { display: grid; gap: clamp(4px, 2cqh - 8px, 8px); }
.param { display: grid; grid-template-columns: 40px 1fr 76px 22px; gap: 12px; align-items: center; }
.param input[type=range] {
  width: 100%;
  min-width: 0;
  height: 28px;
  margin: 0;
  cursor: pointer;
  color: var(--primary);
}
.param input:disabled { color: var(--muted); cursor: not-allowed; }
@supports selector(input::-webkit-slider-thumb) {
  .param input[type=range] {
    appearance: none;
    background: linear-gradient(to right, currentColor var(--fill), var(--line) var(--fill)) center / 100% 3px no-repeat;
  }
  .param input::-webkit-slider-thumb {
    appearance: none;
    width: 12px;
    height: 12px;
    border-radius: 50%;
    background: currentColor;
  }
}
.param .input { padding-inline: 8px; text-align: right; }
@container workflow (max-height: 720px) {
  #training-plan .pulse { height: 68px; }
}

/* Three protocol blocks share one sample-clock progress rule. */
.phase-strip {
  flex: none;
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  width: 100%;
  max-width: 1440px;
  margin-inline: auto;
}
.phase-strip > div {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding-block: clamp(10px, 1.8vh, 16px);
  color: var(--muted);
}
.phase-strip > div::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: var(--line-strong); }
.phase-strip .done::before { background: var(--success); }
.phase-strip [aria-current] { color: var(--primary); font-weight: 600; }
.phase-strip [aria-current]::before { background: var(--primary); }
.phase-strip small { font-weight: 400; color: var(--muted); }
.phase-strip progress {
  grid-column: 1 / -1;
  appearance: none;
  border: 0;
  background: var(--line);
  width: 100%;
  height: 2px;
}
progress::-webkit-progress-bar { background: var(--line); }
progress::-webkit-progress-value { background: var(--primary); }
progress::-moz-progress-bar { background: var(--primary); }

.monitoring { grid-template-columns: minmax(0, .96fr) minmax(0, 1.04fr); }
.monitoring .hand-column {
  border-left: 0;
  grid-template-rows: minmax(230px, 1fr) clamp(146px, 27cqh, 208px);
}
.live-waveform, .event-log, .monitor-column .live-chart {
  border-top: 1px solid var(--line);
  padding-top: var(--space);
}
.live-waveform { min-height: 0; }
.monitor-column {
  border-left: 1px solid var(--line);
  gap: var(--space);
  grid-template-rows: auto minmax(156px, 1fr) minmax(128px, 1.2fr);
}
.readouts { display: grid; grid-template-columns: repeat(3, 1fr); }
.readouts > div { padding-inline: var(--gutter); }
.readouts > div:first-child { padding-left: 0; }
.readouts > div:last-child { padding-right: 0; }
.readouts > div + div { border-left: 1px solid var(--line); }
.readouts dd { display: grid; grid-template-rows: 36px 18px; gap: 6px; margin-top: 6px; align-items: center; }
.readouts strong { font-size: var(--fs-title); line-height: 36px; font-weight: 600; white-space: nowrap; }
.readouts small { font-weight: 400; white-space: nowrap; }
.readouts .confidence { font-size: calc(var(--fs-title) * 1.4); color: var(--primary); }
.threshold-bar { position: relative; height: 4px; background: var(--line); }
.threshold-bar span { display: block; height: 100%; background: var(--primary); }
.threshold-bar i { position: absolute; top: -3px; width: 1px; height: 10px; background: var(--amber); }
.event-log { display: flex; flex-direction: column; gap: 10px; min-height: 0; }
.event-list { overflow: auto; list-style: none; margin: 0; padding: 0; }
.event-list li {
  display: flex;
  align-items: center;
  gap: 16px;
  min-height: clamp(30px, 4.8cqh, 40px);
  padding-block: 4px;
  border-bottom: 1px solid var(--line);
  overflow-wrap: anywhere;
}
.event-list span { flex: none; font-family: var(--mono); font-size: var(--fs-meta); color: var(--muted); }
.event-list small { flex: none; margin-left: auto; }
</style>
