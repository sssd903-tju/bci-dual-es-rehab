<script setup lang="ts">
import { computed } from "vue";
import { FolderOpen, RotateCw } from "lucide-vue-next";
import {
  config, online, desktop, bridgeUrl, bridgePid, restartBridge, restarting,
  openRecordingsDir, live, busy,
} from "../services/consoleStore";

const rows = computed(() => {
  const safety = config.value!.safety;
  return [
    ["峰值电流", safety.current_ma, "mA"], ["单相脉宽", safety.width_us, "μs"],
    ["脉冲频率", safety.frequency_hz, "Hz"], ["单相电荷", safety.charge_uc, "μC"],
    ["刺激串时长", safety.duration_ms, "ms"], ["上调步长", safety.step_ma, "mA"],
    ["看门狗超时", safety.watchdog_s, "s"],
  ];
});
</script>

<template>
  <header class="page-heading">
    <h1 class="page-title">系统设置</h1>
    <div class="row">
      <span class="status-text" :class="{ ok: online }" role="status">
        <i class="dot" :class="{ ok: online }" />{{ online ? "信号桥已连接" : "信号桥离线" }}
      </span>
      <button class="btn" v-if="desktop" @click="openRecordingsDir"><FolderOpen :size="15" />打开记录目录</button>
    </div>
  </header>
  <div class="preferences">
    <div class="settings-list">
      <section class="settings-group">
        <h2 class="section-title">通信与存储</h2>
        <div class="setting">
          <span class="label">{{ desktop ? "桌面信号桥" : "独立信号桥" }}</span>
          <output>{{ bridgeUrl || "等待分配端口" }} <template v-if="bridgePid"> · PID {{ bridgePid }}</template></output>
          <button v-if="desktop" class="btn" @click="restartBridge"
            :disabled="busy || restarting || !online || live?.running || live?.safety.latched">
            <RotateCw :size="15" />重启信号桥
          </button>
        </div>
        <div class="setting">
          <span class="label">采集模式</span>
          <output>合成脑电 · {{ config!.channels.length }} 导联 · {{ config!.fs }} Hz · 模拟刺激应答</output>
        </div>
        <div class="setting">
          <span class="label">本机记录</span>
          <output>{{ desktop ? 'eeg-bridge/recordings/' : 'recordings/（默认）' }}　明文存储，仅使用虚构档案。</output>
        </div>
      </section>
      <section class="settings-group">
        <div class="section-header">
          <h2>FES 安全互锁</h2><span class="status-text">仿真限制 · 只读</span>
        </div>
        <table class="table">
          <thead><tr><th>限制项</th><th>上限</th><th>单位</th></tr></thead>
          <tbody><tr v-for="row in rows" :key="row[0]"><td v-for="v in row" :key="v">{{ v }}</td></tr></tbody>
        </table>
      </section>
      <section class="settings-group">
        <h2>Mode B 接口</h2>
        <p>C 组首段结束后，交接文件含静息功率、对称性、任务指标及策略提示。需人工复核后另开会话。</p>
        <output>eeg1_handoff.v1</output>
      </section>
    </div>
  </div>
</template>

<style scoped>
.preferences { flex: 1; min-height: 0; overflow: auto; container-type: size; }
.settings-list { padding-inline: var(--gutter); padding-bottom: 20px; max-width: 1100px; }
.settings-group { display: grid; row-gap: 16px; padding-block: 24px; }
.settings-group + .settings-group { border-top: 1px solid var(--line); }
.setting { display: grid; grid-template-columns: 176px minmax(0, 1fr) auto; align-items: center; }
.settings-group .label { color: var(--ink-secondary); margin: 0; }
.settings-group output { overflow-wrap: anywhere; user-select: text; }
.settings-group p { margin: 0; color: var(--ink-secondary); }
@container (max-height: 790px) {
  .settings-group { padding-block: 16px; row-gap: 12px; }
  .table :is(th, td) { padding-block: 8px; }
}
@container (max-height: 675px) {
  .settings-group { padding-block: 12px; row-gap: 8px; }
  .table :is(th, td) { padding-block: 6px; }
}
</style>
