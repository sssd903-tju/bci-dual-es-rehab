<script setup lang="ts">
import EegScope from '../components/EegScope.vue';
import CorticalTopoMap from '../components/CorticalTopoMap.vue';
import { live, config } from '../services/consoleStore';
</script>

<template>
  <div class="heading row">
    <h1>信号监测</h1>
    <span class="badge" :class="{teal:live!.eeg.quality}">{{live!.eeg.quality?'质量合格':'判决阻断'}}</span>
    <div class="grow"></div>
    刺激伪迹消隐 ·
    {{live!.eeg.blank}}
    个采样点
  </div>
  <div class="two"><EegScope/><CorticalTopoMap/></div>
  <div class="heading row"><h2>导联与阻抗</h2><small>上限 {{config!.impedance_kohm}} kΩ</small></div>
  <div class="leads">
    <div class="panel" v-for="(ch,i) in config!.channels">
      <div class="row between">
        <b>{{ch}}</b>
        <small :class="live!.eeg.bad[i]?'danger':'good'">{{live!.eeg.bad[i]?'异常':'正常'}}</small>
      </div>

      {{live!.eeg.impedance[i]??'—'}}
      kΩ
    </div>
  </div>
</template>
