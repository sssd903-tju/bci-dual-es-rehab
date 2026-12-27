<script setup lang="ts">
import { computed, ref } from "vue";
import { Play } from "lucide-vue-next";
import CalibrationMetrics from "../components/CalibrationMetrics.vue";
import DeleteButton from "../components/DeleteButton.vue";
import Hand3DStage from "../components/Hand3DStage.vue";
import { gestureId, gestures, gesture, choose, locked, patient, affectedSide, calibrate, calibration } from "../services/consoleStore";

const pending = ref(false);
const disabled = computed(() => locked.value || pending.value || !patient.value || patient.value.archived);
async function updateModel(action: "run" | "save" | "load" | "reset") {
  if (disabled.value) return;
  pending.value = true;
  try {
    await calibrate(action);
  } finally {
    pending.value = false;
  }
}
</script>

<template>
  <header class="page-heading">
    <h1 class="page-title">个体校准</h1>
    <span class="status-text"><i class="dot"></i>合成脑电 · 模拟校准</span>
  </header>

  <div class="calibration-workbench workflow-grid tabular">
    <section class="setup-pane" aria-labelledby="setup-title">
      <Hand3DStage>
        <h2 id="setup-title">选择校准手势</h2>
      </Hand3DStage>
      <div class="row-between status-text">
        <span v-if="affectedSide">患侧 · {{ affectedSide === "left" ? "左手" : "右手" }}</span>
        <span v-if="gesture">CH{{ gesture.channel }} · {{ gesture.muscle }}</span>
      </div>
      <div class="segmented" role="group" aria-label="校准手势">
        <button v-for="g in gestures" :key="g.id" :title="g.name" :disabled="disabled"
          :class="{ active: gestureId === g.id }" :aria-pressed="gestureId === g.id" @click="choose(g.id)">
          {{ g.name.split('（')[0] }}
        </button>
      </div>
    </section>

    <aside class="model-pane" aria-labelledby="model-title" :aria-busy="pending">
      <section class="model-overview">
        <div class="section-header">
          <h2 id="model-title">CSP + LDA 校准</h2>
          <span class="gate" :class="{ pass: calibration.stats }" role="status">
            <i class="dot"></i>{{ pending ? "处理中" : calibration.stats ? "模型已启用" : "未启用" }}
          </span>
        </div>
        <p>用 12 个静息窗和 12 个运动想象窗训练二分类模型。四折交叉验证准确率仅反映合成数据的可分性。</p>
        <div class="readout">
          <div>当前解码器<strong :class="{ ready: calibration.stats }">{{ calibration.stats ? "CSP + LDA" : "ERD" }}</strong></div>
          <div>交叉验证准确率
            <strong :class="{ placeholder: !calibration.stats }">{{ calibration.stats ? (calibration.stats.cv * 100).toFixed(1) + "%" : "—" }}</strong>
          </div>
        </div>
        <CalibrationMetrics :result="calibration.stats" />
      </section>

      <section class="archive-controls">
        <div class="section-header">
          <h2>本地模型</h2>
          <span class="status-text" :class="{ ok: calibration.saved }">{{ calibration.saved ? "已有本地模型" : "尚未保存" }}</span>
        </div>
        <p>模型按患者档案、患侧和手势分别保存。</p>
        <div class="model-buttons">
          <button class="btn" :disabled="disabled || !calibration.stats" @click="updateModel('save')">
            保存模型
          </button>
          <button class="btn" :disabled="disabled || !calibration.saved" @click="updateModel('load')">
            载入模型
          </button>
        </div>
      </section>

      <div class="launch">
        <DeleteButton action="切回 ERD" :disabled="disabled || !calibration.stats"
          warning="将卸载当前模型，未保存的校准结果会丢失。已保存的本地模型不受影响。" @confirm="updateModel('reset')">
          <strong>{{ patient?.name }} · {{ gesture?.name }}</strong>
        </DeleteButton>
        <button class="btn btn-primary" :disabled="disabled" @click="updateModel('run')">
          <Play :size="16" />运行模拟校准
        </button>
      </div>
    </aside>
  </div>
</template>

<style scoped>
.calibration-workbench { grid-template-columns: minmax(0, 1.1fr) minmax(400px, 1fr); }
.calibration-workbench p { margin: 0; color: var(--ink-secondary); }
.setup-pane, .model-pane {
  overflow: auto;
  padding: 20px var(--gutter);
  min-width: 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
.setup-pane { gap: 16px; }
.setup-pane .segmented button { padding-inline: 4px; white-space: nowrap; }
.setup-pane .hand-view { flex: 1; min-height: 292px; }
.launch {
  margin-top: auto;
  flex: none;
  position: sticky;
  bottom: 0;
  background: var(--surface);
  border-top: 1px solid var(--line);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding-top: 16px;
  color: var(--ink-secondary);
}
.launch .btn { height: 44px; padding-inline: 24px; font-weight: 600; }
.model-pane {
  scroll-padding-bottom: 96px;
  border-left: 1px solid var(--line);
  color: var(--ink-secondary);
  overflow-wrap: anywhere;
}
.model-pane > section { flex: none; }
.model-overview, .archive-controls { display: flex; flex-direction: column; gap: 16px; }
.archive-controls { margin-block: 24px; border-top: 1px solid var(--line); padding-top: 24px; }
.gate { display: inline-flex; align-items: center; gap: 8px; font-size: var(--fs-meta); color: var(--muted); }
.gate .dot { background: currentColor; }
.gate.pass, .ready { color: var(--success); }
.readout { display: grid; grid-template-columns: repeat(2, 1fr); margin-block: 8px; }
.readout > div { font-size: var(--fs-meta); }
.readout > div + div { border-left: 1px solid var(--line); padding-left: 16px; }
.readout strong { display: block; font-size: var(--fs-body); line-height: 28px; margin-top: 4px; font-weight: 600; }
.readout > div:last-child strong { font-size: var(--fs-title); color: var(--ink); }
.model-buttons { display: grid; grid-template-columns: 1fr 1.1fr; gap: 8px; align-items: center; }
@container workflow (max-height: 650px) {
  .setup-pane, .model-pane { padding-block: 16px; }
  .model-overview, .archive-controls { gap: 10px; }
  .archive-controls { margin-block: 16px; padding-top: 12px; }
  .readout { margin: 0; }
  .launch { padding-top: 12px; }
}
</style>
