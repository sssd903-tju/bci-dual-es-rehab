<script setup lang="ts">
import { computed } from 'vue';
import { Play, Pause, Square, Hand, SlidersHorizontal, Radio, ScrollText, Check } from 'lucide-vue-next';
import Hand3DStage from '../components/Hand3DStage.vue';
import StimWaveformScope from '../components/StimWaveformScope.vue';
import TrendChart from '../components/TrendChart.vue';
import Eeg1ReportDialog from '../components/Eeg1ReportDialog.vue';
import { config, live, gestureId, gestures, patientId, calibration, percent, clock, phaseName, plan, fes, choose, control, locked, showReport, online } from '../services/consoleStore';
const s = computed(() => live.value!);
const current = computed(() => s.value.patient_id === patientId.value);
const phase = computed(() => current.value ? s.value.phase : 'idle');
const step = computed(() => phase.value === 'complete' ? 3 : phase.value === 'post_resting' ? 2 : ['idle', 'pre_resting', 'aborted'].includes(phase.value) ? 0 : 1);
const params = [
  { key: 'current_ma', name: '电流', unit: 'mA', step: .1, min: .1, max: Math.min(config.value!.safety.current_ma, config.value!.safety.step_ma) },
  { key: 'width_us', name: '脉宽', unit: 'μs', step: 1, min: 1, max: config.value!.safety.width_us },
  { key: 'frequency_hz', name: '频率', unit: 'Hz', step: 1, min: 1, max: config.value!.safety.frequency_hz }
] as const;
</script>

<template>
  <div class="training">
    <div class="heading row">
      <h1>训练控制台</h1>
      <span class="badge" :class="{teal:s.running&&!s.paused}">{{s.paused?'已暂停':phaseName[phase]}}</span>
      <div class="grow"></div>
      <template v-if="s.running">
        <b>试次 {{s.trial}} / {{plan.trials}}　触发 {{s.hits}} 次</b>
        <button :disabled="!online" @click="control('stop')"><Square/>终止</button>
        <button class="primary" :disabled="!online" @click="control(s.paused?'resume':'pause')">
          <Play v-if="s.paused"/>
          <Pause v-else/>
          {{s.paused?'继续训练':'暂停训练'}}
        </button>
      </template>
      <template v-else>
        <button v-if="phase==='complete'&&s.patient_id===patientId" @click="showReport(s.session_id)">
          查看 EEG1 报告
        </button>
        <small>预计 {{clock(plan.pre_seconds+plan.post_seconds+plan.trials*5.6)}}</small>
        <button class="primary" :disabled="locked||!patientId||s.safety.latched" @click="control('start')">
          <Play/>
          开始训练
        </button>
      </template>
    </div>
    <div class="steps row">
      <div v-for="(title,i) in ['EEG0　静息基线','MI-FES　运动想象与反馈','EEG1　提取检查窗']" :class="{here:step===i,done:step>i}">
        <i><Check v-if="step>i"/><template v-else>{{i+1}}</template></i>
        {{title}}

        <small>
          {{step===i&&s.running?(s.remaining/10).toFixed(1)+' s':[plan.pre_seconds+' s',plan.trials+' 次',plan.post_seconds+' s'][i]}}
        </small>
      </div>
      <progress :max="s.total||1" :value="current?s.elapsed:0"></progress>
    </div>
    <div class="training-grid">
      <section class="panel hand">
        <div class="row between"><h2><Hand/>目标手势</h2><small>运动引导 · 3D</small></div>
        <Hand3DStage/>
        <div class="gesture-options">
          <button v-for="g in gestures" :title="g.name" :disabled="locked" :class="{selected:gestureId===g.id}" @click="choose(g.id)">
            {{g.name.split('（')[0]}}
          </button>
        </div>
      </section>
      <section class="panel settings">
        <h2><SlidersHorizontal/>训练参数</h2>
        <fieldset :disabled="locked">
          <div class="row between">
            <label for="arm">训练方案</label>
            <select id="arm" v-model="plan.protocol_arm">
              <option value="arm_a_active">A 组 · 主动训练</option>
              <option value="arm_c_block1_active">C 组 · 主动首段</option>
            </select>
          </div>
          <div class="three">
            <label>基线 (s)<input v-model.number="plan.pre_seconds" type="number" min="1" max="180"></label>
            <label>试次数<input v-model.number="plan.trials" type="number" min="1" max="100"></label>
            <label>提取 (s)<input v-model.number="plan.post_seconds" type="number" min="1" max="180"></label>
          </div>
          <div class="row between divider"><b>FES 刺激参数</b><small>起始上限 {{params[0].max}} mA</small></div>
          <div v-for="p in params" class="param">
            <label :for="p.key">{{p.name}}</label>
            <input type="range" :min="p.min" :max="p.max" :step="p.step" v-model.number="fes[p.key]" :aria-label="p.name">
            <input type="number" :id="p.key" :min="p.min" :max="p.max" :step="p.step" v-model.number="fes[p.key]">
            <small>{{p.unit}}</small>
          </div>
        </fieldset>
        <StimWaveformScope/>
      </section>
      <section class="panel metrics">
        <div class="row between">
          <h2><Radio/>意图解码</h2>
          <small>
            {{s.running?s.plan?.decoder:calibration.stats?'CSP + LDA':'ERD'}}
            · 连续
            {{config!.dwell}}
            窗
          </small>
        </div>
        <div class="row signals">
          <div class="dial" :style="{'--value':percent(s.mi.confidence)}">
            <strong>{{percent(s.mi.confidence)}}</strong>
          </div>
          <div class="measure">
            <small>对侧 ERD</small>
            <b>{{s.mi.valid?s.mi.erd_db.toFixed(1)+' dB':'—'}}</b>
            <small>驻留 {{s.mi.dwell}} 窗</small>
          </div>
          <TrendChart/>
        </div>
      </section>
      <section class="panel feed">
        <div class="row between"><h2><ScrollText/>事件日志</h2><small>采样时钟</small></div>
        <div class="scroll" :key="s.events.at(-1)?.sample">
          <div class="event row" v-for="e in current?[...s.events].reverse():[]">
            <small>{{clock(e.sample/config!.fs)}}.{{e.sample%250/25}}</small>
            {{e.label}}
            <small v-if="e.trial">#{{e.trial}}</small>
          </div>
          <div v-if="!current||!s.events.length" class="empty">等待训练开始</div>
        </div>
      </section>
    </div>
  </div>
  <Eeg1ReportDialog/>
</template>
