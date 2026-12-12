<script setup lang="ts">
import { ref } from 'vue'
import { Cable, ShieldCheck } from 'lucide-vue-next'
import { base, busy, connect, error } from '../services/consoleStore'
import type { SafetyLimits, Snapshot } from '../types/protocol'
defineProps<{data?:Snapshot}>()
const url=ref(base.value)
const fields:Record<keyof SafetyLimits,string>={
  max_current_ma:'最大电流 (mA)', max_pulse_width_us:'最大脉宽 (μs)',
  max_frequency_hz:'最大频率 (Hz)', max_charge_uc:'单相电荷上限 (μC)',
  max_duration_s:'单组最长时长 (s)',max_step_ma:'最大上调步长 (mA)',
  min_ramp_s:'最短渐变时间 (s)',max_ramp_s:'最长渐变时间 (s)',
}
function apply() {
  try {
    if (!url.value) return connect('')
    const endpoint=new URL(url.value)
    if(!['127.0.0.1','localhost','[::1]'].includes(endpoint.hostname) ||
       !['http:','https:'].includes(endpoint.protocol)) throw Error()
    url.value=endpoint.origin
    connect(url.value)
  } catch {error.value='请输入本机 HTTP 或 HTTPS 桥服务地址'}
}
</script>
<template>
  <section class="view">
    <h1>系统与硬件设置</h1>
    <form class="panel stack" @submit.prevent="apply">
      <div class="row"><Cable/><h2>桥服务地址</h2></div>
      <div class="row"><input aria-label="桥服务地址" type="url" v-model.trim="url" placeholder="同源 /api · 开发代理至 http://127.0.0.1:8780">
        <button class="primary" :disabled="busy||data?.engine.running">保存并重连</button>
      </div>
      <small>留空使用同源接口。仅连接本机模拟服务。</small>
    </form>
    <section class="panel stack" v-if="data">
      <div class="row"><ShieldCheck/><h2>安全互锁硬限制</h2><span class="badge">{{data.instance_id?'模拟配置':'默认预览'}} · 只读</span></div>
      <table>
        <thead><tr><th>限制项</th><th><span class="badge">MI-FES</span></th><th><span class="badge good">TEAS-Deqi</span></th></tr></thead>
        <tbody><tr v-for="(title,key) in fields" :class="{charge:key==='max_charge_uc'}"><td>{{title}}</td><td>{{data.safety_limits.mi_fes[key]}}</td><td>{{data.safety_limits.teas_deqi[key]}}</td></tr></tbody>
      </table>
      <small>模拟时钟看门狗超时 {{data.hardware.watchdog_timeout_s}} s。解除急停需要操作员编号与新心跳。</small>
    </section>
    <section class="panel stack">
      <h2>MetaBCI 与硬件接口</h2>
      <p>brainflow 按样本分块采集，标记对齐阶段边界。brainda 使用因果滤波和尾随窗口。当前使用原生模拟流程。</p>
      <p>UltraMicro 接口支持分片组包。刺激命令经安全互锁检查，协议采用序号匹配的 ACK 和 CRC16-CCITT。工作台未连接真实硬件。</p>
    </section>
  </section>
</template>

<style scoped>
table {table-layout:fixed;white-space:normal}
td:not(:first-child) {color:var(--primary);font-weight:600}
td:last-child {color:var(--teal)}
.charge {background:#f3f9fa;font-weight:600}
tr:hover {background:var(--surface-hover)}
form input {flex:1;min-width:150px}
</style>
