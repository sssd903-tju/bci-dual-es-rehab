<script setup lang="ts">
import { ref, watch, onMounted, onUnmounted } from "vue";
import { Activity, Pause, Play, Square, History, PanelsTopLeft, SlidersHorizontal, Settings } from "lucide-vue-next";
import {
  connect, disconnect, online, live, control, error, config, busy, phaseName,
  clock, desktop, bridgeUrl, connectionError, restartBridge, canRestart, restarting, patient, patientId,
} from "./services/consoleStore";
import StartupSplash from "./components/StartupSplash.vue";
import PatientArchive from "./components/PatientArchive.vue";
import LiveLinkPanel from "./components/LiveLinkPanel.vue";
import Eeg1ReportDialog from "./components/Eeg1ReportDialog.vue";
import SessionControlView from "./views/SessionControlView.vue";
import SignalMonitorView from "./views/SignalMonitorView.vue";
import CalibrationView from "./views/CalibrationView.vue";
import ClinicalHistoryView from "./views/ClinicalHistoryView.vue";
import ConsoleSettingsView from "./views/ConsoleSettingsView.vue";

const views = {
  control: SessionControlView,
  signals: SignalMonitorView,
  calibration: CalibrationView,
  history: ClinicalHistoryView,
  settings: ConsoleSettingsView,
};
type TabId = keyof typeof views;
const splash = ref(!window.matchMedia("(prefers-reduced-motion: reduce)").matches);
const activeTab = ref<TabId>("control");
const main = ref<HTMLElement>();
// KeepAlive retains the DOM nodes, but detaching a scroll pane can reset its
// native scroll offset. Restore only panes the operator actually scrolled.
let positions = new WeakMap<HTMLElement, number>();
function rememberScroll(event: Event) {
  const pane = event.target;
  if (pane instanceof HTMLElement) positions.set(pane, pane.scrollTop);
}
watch(patientId, () => { positions = new WeakMap(); });
watch(activeTab, () => {
  main.value?.querySelectorAll<HTMLElement>("*").forEach(pane => {
    const top = positions.get(pane);
    if (top) pane.scrollTop = top;
  });
}, { flush: "post" });
const operator = ref("");
watch(() => live.value?.safety.latched, () => { operator.value = ""; });
const mainTabs = [
  { id: "control", label: "训练控制台", icon: PanelsTopLeft },
  { id: "signals", label: "信号监测", icon: Activity },
  { id: "calibration", label: "个体校准", icon: SlidersHorizontal },
  { id: "history", label: "训练记录", icon: History },
] as const;

function toggleSession() {
  if (live.value?.running && online.value && !busy.value)
    void control(live.value.paused ? "resume" : "pause");
}
function handleSpace(event: KeyboardEvent) {
  if (event.code !== "Space" && event.key !== " ") return;
  if (!live.value?.running || !online.value || splash.value || event.defaultPrevented ||
      event.isComposing || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
  const interactive = '[tabindex="0"],.trend-chart,svg[tabindex],button,a,summary,input,select,textarea,[role="button"],[contenteditable],dialog,[role="dialog"],[aria-modal="true"]';
  if (document.activeElement?.closest(interactive) || (event.target instanceof Element && event.target.closest(interactive))
      || document.querySelector('dialog[open],[role="dialog"]:not([hidden],[aria-hidden="true"]),[aria-modal="true"]:not([hidden])')) return;
  event.preventDefault();
  if (!event.repeat) toggleSession();
}
onMounted(() => {
  window.addEventListener("keydown", handleSpace);
  void connect();
});
onUnmounted(() => {
  window.removeEventListener("keydown", handleSpace);
  disconnect();
});
</script>

<template>
  <StartupSplash v-if="splash" :ready="online" @done="splash = false" />
  <div class="app-shell" :inert="!!splash">
    <aside class="sidebar">
      <header class="brand">
        <div class="brand-title">脑机双模电刺激</div>
        <small>中西医融合卒中康复工作台</small>
      </header>

      <!-- Primary Navigation -->
      <nav class="nav-section" aria-label="工作台导航">
        <button
          v-for="tab in mainTabs"
          :key="tab.id"
          :aria-current="activeTab === tab.id ? 'page' : undefined"
          class="nav-item"
          :class="{ active: activeTab === tab.id }"
          @click="activeTab = tab.id"
        >
          <component :is="tab.icon" :size="18" />
          <span>{{ tab.label }}</span>
        </button>
      </nav>

      <PatientArchive />
      <div class="sidebar-bottom">
        <LiveLinkPanel />
        <button
          class="nav-item"
          :class="{ active: activeTab === 'settings' }"
          :aria-current="activeTab === 'settings' ? 'page' : undefined"
          @click="activeTab = 'settings'"
        >
          <Settings :size="18" />
          <span>系统设置</span>
        </button>
      </div>
    </aside>

    <main ref="main" class="main-area" @scroll.capture="rememberScroll">
      <div class="page-container">
        <div v-if="!online" class="bridge-notice row-between compact-toolbar" role="status">
          <span v-if="restarting">正在重启信号桥…</span>
          <span v-else-if="connectionError">{{ connectionError }}</span>
          <span v-else>
            正在连接本机信号桥…
            <template v-if="desktop && !bridgeUrl">若 macOS 询问是否允许访问「下载」文件夹，工作台需要此权限才能读取项目和保存记录。</template>
          </span>
          <button v-if="desktop && connectionError" class="btn" :disabled="!canRestart" @click="restartBridge">重启信号桥</button>
        </div>
        <form v-if="live?.safety.latched" class="connection-error row compact-toolbar"
          @submit.prevent="control('clear-estop', operator.trim())">
          <strong>急停已锁存 · 输出已停用</strong>
          <span>{{ live.safety.fault }}</span>
          <input class="input" required v-model="operator" aria-label="操作员编号" placeholder="操作员编号" />
          <button class="btn" :disabled="!online || busy || !operator.trim()">确认停机并解锁</button>
        </form>
        <div v-if="error" class="connection-error row-between" role="alert">
          {{ error }}
          <button class="text-action" aria-label="关闭提示" @click="error = ''">关闭</button>
        </div>
        <template v-if="config && live">
          <KeepAlive>
            <component :is="views[activeTab]" />
          </KeepAlive>
          <footer v-if="live.running" class="session-actions tabular" aria-label="会话控制">
            <strong class="session-phase" role="status">
              <i class="dot" :class="!online ? 'fault' : live.paused ? 'warn' : 'current'"></i>
              {{ !online ? '信号中断' : live.paused ? '已暂停' : phaseName[live.phase] }}
              <span>{{ patient?.name }}</span>
              <span>试次 {{ live.trial }} / {{ live.plan?.trials }}　触发 {{ live.hits }} 次</span>
              <span>{{ clock(live.elapsed / 10) }} / {{ clock(live.total / 10) }}</span>
            </strong>
            <button class="btn btn-primary" aria-keyshortcuts="Space" :disabled="busy || !online" @click="toggleSession">
              <Play v-if="live.paused" :size="15" /><Pause v-else :size="15" />
              {{ live.paused ? "继续" : "暂停" }} <kbd>Space</kbd>
            </button>
            <button class="btn end-session" :disabled="busy || !online" @click="control('stop')">
              <Square :size="14" />结束训练
            </button>
          </footer>
        </template>
      </div>
    </main>
    <Eeg1ReportDialog />
  </div>
</template>

<style scoped>
.bridge-notice { padding: 8px var(--gutter); color: var(--amber); background: var(--amber-soft); overflow-wrap: anywhere; }
.connection-error .input { width: 144px; margin-left: auto; }
.session-phase > span:first-of-type { max-width: 12em; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
</style>
