<script setup lang="ts">
import { Save, FolderOpen, Play } from 'lucide-vue-next';
import { gestureId, gestures, choose, locked, patient, calibrate, calibration, percent } from '../services/consoleStore';
import Hand3DStage from '../components/Hand3DStage.vue';
</script>

<template>
  <div class="heading row"><h1>个体校准</h1><span class="badge">合成脑电</span></div>
  <div class="two">
    <section class="panel vertical">
      <h2>选择校准手势</h2>
      <Hand3DStage/>
      <div class="gesture-options">
        <button v-for="g in gestures" :disabled="locked" :class="{selected:gestureId===g.id}" @click="choose(g.id)">
          {{g.name.split('（')[0]}}
        </button>
      </div>
    </section>
    <section class="panel vertical">
      <h2>CSP + LDA 校准</h2>
      <p>使用 12 个静息窗和 12 个运动想象窗，按手势训练二分类模型。四折交叉验证仅反映合成数据的可分性。</p>
      <div class="row between">当前解码器<b>{{calibration.stats?'CSP + LDA':'ERD'}}</b></div>
      <div class="row between">
        交叉验证准确率
        <b>{{calibration.stats?percent(calibration.stats.cv):'—'}}</b>
      </div>
      <div class="row between">
        对侧 ERD 对比
        <b>{{calibration.stats?calibration.stats.erd_db.toFixed(2)+' dB':'—'}}</b>
      </div>
      <fieldset class="vertical" :disabled="locked||!patient">
        <button class="primary" @click="calibrate('run')"><Play/>运行模拟校准</button>
        <div class="row">
          <button :disabled="!calibration.stats" @click="calibrate('save')"><Save/>保存模型</button>
          <button :disabled="!calibration.saved" @click="calibrate('load')"><FolderOpen/>载入模型</button>
          <button :disabled="!calibration.stats" @click="calibrate('reset')">切回 ERD</button>
        </div>
      </fieldset>
      <small>{{calibration.saved?'已找到本地模型':'尚无本地模型'}} · 按档案、患侧和手势管理</small>
    </section>
  </div>
</template>
