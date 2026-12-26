<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { RefreshCw } from "lucide-vue-next";
import TrendChart, { type ChartPoint } from "../components/TrendChart.vue";
import { historyRows, history, showReport, gestures, online, live, patientId } from "../services/consoleStore";
import type { Arm, GestureId, HistoryRow } from "../types/protocol";

onMounted(history);
const filterArm = ref<Arm | "all">("all");
const filterGesture = ref<GestureId | "all">("all");
const filterStatus = ref<HistoryRow["status"] | "all">("all");
function clearFilters() {
  filterArm.value = filterGesture.value = filterStatus.value = "all";
}
watch(patientId, clearFilters);

const filtered = computed(() => historyRows.value.filter(row =>
  (filterArm.value === "all" || row.protocol_arm === filterArm.value)
  && (filterGesture.value === "all" || row.gesture_id === filterGesture.value)
  && (filterStatus.value === "all" || row.status === filterStatus.value)
));
function triggerRate(row: HistoryRow) {
  return row.results.length ? row.results.filter(v => v.hit).length / row.results.length : null;
}
function gestureName(id: GestureId) {
  return gestures.value.find(g => g.id === id)?.name.split("（")[0] ?? "—";
}
function formatTime(start: string) {
  return new Date(start).toLocaleString("zh-CN", { hour12: false });
}
function percent(rate: number | null) {
  return rate == null ? "—" : (rate * 100).toFixed(1) + "%";
}

const summary = computed(() => {
  const rows = filtered.value;
  const rates = rows.map(triggerRate).filter(rate => rate !== null);
  const mean = rates.length ? rates.reduce((sum, rate) => sum + rate, 0) / rates.length : null;
  return [
    { label: "总训练次数", value: rows.length, unit: "次" },
    { label: "累计判决试次", value: rows.reduce((sum, row) => sum + row.results.length, 0), unit: "次" },
    { label: "平均触发率", value: percent(mean), hint: "取各场训练触发率的平均值，排除无试次结果的训练。" },
    { label: "EEG1 已提取", value: rows.filter(row => row.ready).length, unit: "次" },
  ];
});

const chartPoints = computed<ChartPoint[]>(() => {
  const slice = filtered.value.slice(0, 10).reverse();
  return slice.map((row, idx) => ({
    id: row.session_id,
    series: [row.patient_id, row.affected_side, row.protocol_arm, row.gesture_id, row.decoder].join("/"),
    label: new Date(row.started_at).toLocaleDateString("zh-CN", { month: "2-digit", day: "2-digit" }),
    timestamp: formatTime(row.started_at),
    scenario: gestureName(row.gesture_id),
    side: row.affected_side === "right" ? "右侧" : "左侧",
    completion: row.trials ? row.results.length / row.trials : null,
    ratio: triggerRate(row),
    selected: idx === slice.length - 1,
  }));
});
</script>

<template>
  <header class="page-heading">
    <h1 class="page-title">训练记录</h1>
    <button class="btn" :disabled="!online || !patientId" @click="history"><RefreshCw :size="14" />刷新</button>
  </header>

  <section class="analytics">
    <div class="history-controls compact-toolbar">
      <label>方案
        <select v-model="filterArm" class="select">
          <option value="all">全部方案</option>
          <option value="arm_a_active">A 组 · 主动训练</option>
          <option value="arm_c_block1_active">C 组 · 主动首段</option>
        </select>
      </label>
      <label>目标手势
        <select v-model="filterGesture" class="select">
          <option value="all">全部手势</option>
          <option v-for="g in gestures" :key="g.id" :value="g.id">{{ g.name }}</option>
        </select>
      </label>
      <div class="filter-group">
        状态
        <div class="segmented" role="group" aria-label="筛选训练状态">
          <button v-for="(name, key) in { all: '全部', complete: '已完成', aborted: '已中止' }" :key="key"
            :class="{ active: filterStatus === key }" :aria-pressed="filterStatus === key" @click="filterStatus = key">{{ name }}</button>
        </div>
      </div>
    </div>
    <section class="history-summary" aria-label="筛选结果统计">
      <div v-for="item in summary" :key="item.label" class="summary-cell" :title="item.hint">
        <span>{{ item.label }}</span>
        <strong class="tabular" :class="{ placeholder: item.value === '—' }">{{ item.value }}<small v-if="item.unit">{{ item.unit }}</small></strong>
      </div>
    </section>
    <template v-if="chartPoints.length">
      <div class="section-header">
        <h2 class="section-title">最近 {{ chartPoints.length }} 次趋势</h2>
        <div class="legend"><span>触发率</span><span>完成度</span></div>
      </div>
      <TrendChart :points="chartPoints" />
    </template>
  </section>

  <section class="records">
    <table class="table tabular" aria-label="训练记录">
      <thead>
        <tr>
          <th>开始时间</th><th>方案</th><th>目标手势</th><th>试次</th>
          <th>触发率</th><th>EEG1 状态</th><th>操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in filtered" :key="row.session_id">
          <td><time :datetime="row.started_at">{{ formatTime(row.started_at) }}</time></td>
          <td>{{ row.protocol_arm === "arm_a_active" ? "A 组" : "C 组 · 首段" }}</td>
          <td>{{ gestureName(row.gesture_id) }}</td>
          <td>{{ row.results.length }} / {{ row.trials }}</td>
          <td>{{ percent(triggerRate(row)) }}</td>
          <td>
            <span class="status-text" :class="{ ok: row.ready }">
              <i class="dot" :class="row.ready ? 'ok' : 'warn'"></i>
              {{ row.ready ? "已提取" : row.status === "aborted" ? "已中止" : "缺少报告" }}
            </span>
          </td>
          <td>
            <button class="btn" :disabled="!row.ready || live?.running || !online" @click="showReport(row.session_id)">查看报告</button>
          </td>
        </tr>
      </tbody>
    </table>
    <div v-if="!filtered.length" class="empty-records" role="status">
      <strong>{{ historyRows.length ? "没有符合条件的记录" : "当前档案暂无训练记录" }}</strong>
      <button v-if="historyRows.length" class="btn" @click="clearFilters">清除筛选</button>
    </div>
  </section>
</template>

<style scoped>
.analytics { min-height: 0; overflow: auto; border-bottom: 1px solid var(--line); }
.history-controls, .history-summary {
  display: grid;
  gap: 16px;
  padding: 16px var(--gutter);
}
.history-controls {
  grid-template-columns: 1fr 1fr 1.2fr;
  border-bottom: 1px solid var(--line);
}
.history-controls label, .filter-group {
  min-width: 0; display: grid; grid-template-columns: auto 1fr; align-items: center; gap: 8px; color: var(--ink-secondary); white-space: nowrap;
}
.filter-group .segmented { min-width: 0; grid-auto-columns: auto; }
.filter-group button { padding-inline: 4px; }
.history-summary { grid-template-columns: repeat(4, minmax(0, 1fr)); }
.summary-cell { display: grid; gap: 4px; font-size: var(--fs-meta); color: var(--muted); }
.summary-cell strong { font-size: var(--fs-title); line-height: 1.2; font-weight: 600; color: var(--ink); }
.summary-cell small { font-size: var(--fs-meta); font-weight: 500; margin-left: 4px; color: var(--muted); }
.analytics .section-header { padding: 8px var(--gutter) 0; }
.legend { display: flex; gap: 16px; color: var(--ink-secondary); font-size: var(--fs-meta); }
.legend span { display: flex; align-items: center; gap: 8px; }
.legend span::before { content: ""; width: 16px; height: 2px; background: var(--primary); }
.legend span + span::before { background: var(--completion-bar); height: 12px; width: 8px; }

.records { overflow: auto; flex: 1 0 146px; display: flex; flex-direction: column; container-type: size; margin-bottom: 16px; }
.empty-records { flex: 1; display: grid; place-content: center; justify-items: center; gap: 8px; padding: 24px; color: var(--muted); }
.empty-records strong { color: var(--ink-secondary); font-weight: 500; }
.table { flex: none; table-layout: fixed; border-collapse: separate; border-spacing: 0; font-size: var(--fs-body); }
.table :is(td, th) { padding: 6px 8px; }
.table td { text-wrap: balance; }
.table th:first-child { width: 22%; }
.table th:last-child { width: calc(96px + var(--gutter)); }
.table time { white-space: nowrap; color: var(--ink-secondary); }
.table .btn { height: 32px; }
/* Reserve the header and fit whole rows in the available table pane. */
.table thead tr { height: 38px; }
.table tbody tr { height: clamp(54px, calc((100cqh - 38px) / var(--rows, 3)), 72px); }
@container (min-height: 262px) { .table { --rows: 4; } }
@container (min-height: 318px) { .table { --rows: 5; } }
@container (min-height: 374px) { .table { --rows: 6; } }
.table :is(td, th):first-child { padding-left: var(--gutter); }
.table :is(td, th):last-child { padding-right: var(--gutter); text-align: center; }
.table th {
  position: sticky; top: 0; background: var(--surface-subtle); font-size: var(--fs-body);
  font-weight: 500; color: var(--ink-secondary); white-space: nowrap;
}
.table .status-text { white-space: nowrap; font-size: var(--fs-body); }
@media (max-height: 840px) {
  .history-controls, .history-summary { padding-block: 12px; }
}
@media (max-width: 1180px) {
  .table :is(td, th) { padding-inline: 6px; }
}
</style>
