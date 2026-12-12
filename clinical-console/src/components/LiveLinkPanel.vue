<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Activity, AudioWaveform, OctagonAlert, ShieldCheck, Zap } from 'lucide-vue-next'
import { snapshot, connected, busy, command } from '../services/consoleStore'
const hw = computed(()=>snapshot.value?.hardware)
const operator = ref('')
const unconfirmed = ref(false)
watch(()=>hw.value?.estop_latched, latched=>{if(latched) unconfirmed.value=false})
async function emergencyStop() {
  unconfirmed.value = !await command('safety/estop',{reason:'工作台一键急停'})
}
async function clear() {
  if(await command('safety/clear_estop',{operator_id:operator.value})) operator.value=''
}
</script>
<template>
  <header>
    <div class="instruments">
      <div><AudioWaveform/><span>脑电采集<small>{{!hw?'—':hw.eeg_source==='synthetic'?'合成 EEG':'UltraMicro'}} · {{!connected?'未知':snapshot?.engine.paused?'已暂停':hw?.eeg_connected?'采集中':'待机'}}</small></span></div>
      <div><Activity/><span>{{hw?.sample_rate ?? '—'}} Hz<small>{{hw?.channels.length ?? '—'}} 通道采样</small></span></div>
      <div><Zap/><span>双模式刺激器<small>{{hw?.stimulator_mode==='mock'?'模拟':'—'}} · {{!connected?'状态未知':hw?.output_active?'输出中':'无输出'}}</small></span></div>
      <div><ShieldCheck/><span>安全看门狗<small :class="!connected?'warn':hw?.estop_latched?'red':hw?.watchdog_ok?'ok':''">
        {{!connected?'连接中断':hw?.estop_latched?'急停锁定':hw?.watchdog_ok?'心跳正常':'待机'}}
      </small></span></div>
      <span class="badge simulation">科研模拟</span>
      <button class="danger" @click="emergencyStop"><OctagonAlert/>急停 E-Stop</button>
    </div>
    <div v-if="unconfirmed && !hw?.estop_latched" class="alert" role="alert">急停未获确认，请检查桥服务连接并重试。</div>
    <form v-if="hw?.estop_latched" class="row alert" @submit.prevent="clear">
      <b>急停锁定 · {{hw.estop_reason}}</b>
      <input v-model.trim="operator" required class="push" aria-label="操作员编号" placeholder="操作员编号">
      <button :disabled="!connected || busy || !operator || snapshot?.engine.running">解除急停</button>
    </form>
  </header>
</template>
