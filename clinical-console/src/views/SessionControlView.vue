<script setup lang="ts">
import { computed } from 'vue';
import { Play, Hand, Radio, ScrollText, Check, FileText } from 'lucide-vue-next';
import Hand3DStage from '../components/Hand3DStage.vue';
import StimWaveformScope from '../components/StimWaveformScope.vue';
import TrendChart from '../components/TrendChart.vue';
import TrialTimingBar from '../components/TrialTimingBar.vue';
import { config, live, online, gestureId, gestures, patient, calibration, percent, sampleTime, phaseName, plan, fes, choose, control, locked, showReport, validTiming, canStart } from '../services/consoleStore';
const s = computed(() => live.value!);
const current = computed(() => s.value.patient_id === patient.value?.patient_id);
const mi = computed(() => online.value && current.value ? s.value.mi : undefined);
const phase = computed(() => current.value ? s.value.phase : 'idle');
const step = computed(() => phase.value === 'complete' ? 3 : phase.value === 'post_resting' ? 2 : ['idle', 'pre_resting', 'aborted'].includes(phase.value) ? 0 : 1);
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
const events = computed(() => current.value ? [...s.value.events].reverse() : []);
</script>

<template>
  <header class="page-heading">
    <div class="row">
      <h1 class="page-title">训练控制台</h1>
      <span class="status-text" :class="{ ok: online && s.running && !s.paused, warn: online && s.paused }">
        <i class="dot" :class="{ ok: online && s.running && !s.paused, warn: online && s.paused }" />
        {{ !online ? '信号中断' : s.paused ? '已暂停' : phaseName[phase] }}
      </span>
    </div>
    <div class="row">
      <template v-if="!s.running">
        <button class="btn" v-if="phase === 'complete'" :disabled="locked" @click="showReport(s.session_id)">
          <FileText :size="15" />查看 EEG1 报告
        </button>
        <button class="btn btn-primary" form="training-plan" type="submit" :disabled="!canStart">
          <Play :size="15" />开始训练
        </button>
      </template>
      <span v-else-if="online" class="status-text">当前阶段剩余 {{ (s.remaining / 10).toFixed(1) }} s</span>
    </div>
  </header>
  <div class="training">
    <div class="session-grid">
      <div class="steps" aria-label="训练流程">
        <div v-for="(title, i) in ['EEG0 · 静息基线', 'MI-FES · 运动想象与反馈', 'EEG1 · 提取检查窗']"
          :key="title" :class="{ here: step === i, done: step > i }">
          <i><Check v-if="step > i" :size="14" /><template v-else>{{ i + 1 }}</template></i>
          {{ title }}
          <small>{{ [plan.pre_seconds + ' s', plan.trials + ' 次', plan.post_seconds + ' s'][i] }}</small>
        </div>
        <progress :max="s.total || 1" :value="current ? s.elapsed : 0" aria-label="训练进度" />
      </div>
      <section class="panel hand">
        <div class="section-header">
          <h2 class="row"><Hand :size="17" />目标手势</h2>
          <small>运动引导 · 3D</small>
        </div>
        <Hand3DStage />
        <div class="segmented" role="group" aria-label="目标手势">
          <button v-for="g in gestures" :key="g.id" :title="g.name" :disabled="locked"
            :aria-pressed="gestureId === g.id" :class="{ active: gestureId === g.id }" @click="choose(g.id)">
            {{ g.name.split('（')[0] }}
          </button>
        </div>
      </section>
      <form id="training-plan" class="panel settings" @submit.prevent="control('start')">
        <fieldset :disabled="locked">
          <div class="row-between">
            <h2><label for="arm">训练方案</label></h2>
            <select id="arm" class="select" v-model="plan.protocol_arm">
              <option value="arm_a_active">A 组 · 主动训练</option>
              <option value="arm_c_block1_active">C 组 · 主动首段</option>
            </select>
          </div>
          <div class="plan-fields">
            <label>基线 (s)<input class="input" v-model.number="plan.pre_seconds" type="number" min="1" max="180" required /></label>
            <label>试次数<input class="input" v-model.number="plan.trials" type="number" min="1" max="100" required /></label>
            <label>提取 (s)<input class="input" v-model.number="plan.post_seconds" type="number" min="1" max="180" required /></label>
          </div>
          <div class="row-between divider"><h2>FES 刺激参数</h2><small>起始上限 {{ params[0].max }} mA</small></div>
          <div v-for="p in params" class="param" :key="p.key">
            <label :for="p.key">{{ p.name }}</label>
            <input type="range" :min="p.min" :max="p.max" :step="p.step" v-model.number="fes[p.key]" :aria-label="p.name" />
            <input class="input" type="number" :id="p.key" :min="p.min" :max="p.max" :step="p.step" v-model.number="fes[p.key]" required />
            <small>{{ p.unit }}</small>
          </div>
        </fieldset>
        <StimWaveformScope />
      </form>
      <section class="panel metrics">
        <div class="section-header">
          <h2 class="row"><Radio :size="17" />意图解码</h2>
          <small>{{ s.running ? s.plan?.decoder : calibration.stats ? 'CSP + LDA' : 'ERD' }} · 连续 {{ config!.dwell }} 窗</small>
        </div>
        <div class="row signals">
          <div class="dial" :style="{ '--value': percent(mi?.confidence ?? 0) }">
            <strong>{{ mi?.valid ? percent(mi.confidence) : '—' }}</strong>
          </div>
          <div class="measure">
            <small>对侧 ERD</small>
            <b>{{ mi?.valid ? mi.erd_db.toFixed(1) + ' dB' : '—' }}</b>
            <small>驻留 {{ mi?.dwell ?? '—' }} 窗</small>
          </div>
          <TrendChart />
        </div>
      </section>
      <section class="panel feed" v-if="events.length">
        <div class="section-header"><h2 class="row"><ScrollText :size="17" />事件日志</h2><small>采样时钟</small></div>
        <div class="event-list" :key="events[0].sample">
          <div class="event row" v-for="(e, i) in events" :key="i">
            <small>{{ sampleTime(e.sample, config!.fs) }}</small>
            {{ e.label }}
            <small v-if="e.trial">#{{ e.trial }}</small>
          </div>
        </div>
      </section>
      <TrialTimingBar v-else class="panel" :phases="phases" :duration="duration" />
    </div>
  </div>
</template>
