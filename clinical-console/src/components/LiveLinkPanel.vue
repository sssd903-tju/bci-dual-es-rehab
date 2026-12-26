<script setup lang="ts">
import { Activity, Cable, ShieldCheck, OctagonPause } from 'lucide-vue-next';
import { live, online, control, config, phaseName, clock } from '../services/consoleStore';
</script>

<template>
  <header class="links row">
    <span :class="{good:online}"><Activity/>超微脑电流 <b>{{online?config?.fs+' Hz':'离线'}}</b></span>
    <span :class="{good:online}">
      <Cable/>
      FES 刺激器
      <b>{{!online?'离线':live?.safety.active?'模拟输出':'模拟'}}</b>
    </span>
    <span :class="live?.safety.latched?'danger':online?'good':''">
      <ShieldCheck/>
      互锁看门狗
      <b>{{!online?'离线':live?.safety.latched?'已锁存':live?.safety.authorized?'已授权':'待机'}}</b>
    </span>
    <div class="grow"></div>
    <b v-if="live?.running">{{live.paused?'暂停':phaseName[live.phase]}} · {{clock(live.elapsed/10)}}</b>
    <button class="emergency" @click="control('estop')"><OctagonPause/>急停 E-Stop</button>
  </header>
</template>
