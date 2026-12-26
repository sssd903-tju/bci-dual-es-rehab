<script setup lang="ts">
import { config, online } from '../services/consoleStore';
const safety = config.value!.safety;
const rows = [['峰值电流', safety.current_ma, 'mA'], ['单相脉宽', safety.width_us, 'μs'], ['脉冲频率', safety.frequency_hz, 'Hz'], ['单相电荷', safety.charge_uc, 'μC'], ['刺激串时长', safety.duration_ms, 'ms'], ['上调步长', safety.step_ma, 'mA'], ['看门狗超时', safety.watchdog_s, 's']];
</script>

<template>
  <div class="heading row"><h1>系统设置</h1><span class="badge">只读</span></div>
  <div class="two">
    <section class="panel vertical">
      <h2>FES 安全互锁</h2>
      <table>
        <thead><tr><th>限制项</th><th>上限</th><th>单位</th></tr></thead>
        <tbody><tr v-for="row in rows"><td v-for="v in row">{{v}}</td></tr></tbody>
      </table>
    </section>
    <section class="panel vertical">
      <h2>信号解码桥</h2>
      <b>http://127.0.0.1:8780 · {{online?'已连接':'离线'}}</b>
      <p>超微脑电协议仿真 · 8 导联<br>模拟应答 · 禁止接入人体</p>
      <h2 class="divider">Mode B 接口</h2>
      <p>C 组首段结束后，交接文件包含静息功率、对称性、任务指标及策略提示。需人工复核后另开会话。</p>
      <code>eeg1_handoff.v1</code>
      <small>本机明文存储，仅使用虚构档案。</small>
    </section>
  </div>
</template>
