<script setup lang="ts">
import { ref, onMounted } from 'vue';
import { PanelsTopLeft, Activity, ScanFace, ClipboardList, Settings2, FlaskConical, X } from 'lucide-vue-next';
import StartupSplash from './components/StartupSplash.vue';
import LiveLinkPanel from './components/LiveLinkPanel.vue';
import PatientArchive from './components/PatientArchive.vue';
import BrandMark from './components/BrandMark.vue';
import SessionControlView from './views/SessionControlView.vue';
import SignalMonitorView from './views/SignalMonitorView.vue';
import CalibrationView from './views/CalibrationView.vue';
import ClinicalHistoryView from './views/ClinicalHistoryView.vue';
import ConsoleSettingsView from './views/ConsoleSettingsView.vue';
import { connect, online, live, control, error, config } from './services/consoleStore';
const tabs = [
  { name: '训练控制台', icon: PanelsTopLeft, view: SessionControlView },
  { name: '信号监测', icon: Activity, view: SignalMonitorView },
  { name: '个体校准', icon: ScanFace, view: CalibrationView },
  { name: '训练记录', icon: ClipboardList, view: ClinicalHistoryView },
  { name: '系统设置', icon: Settings2, view: ConsoleSettingsView }
];
const current = ref(0), operator = ref('');
onMounted(connect);
</script>

<template>
  <StartupSplash/>
  <aside>
    <BrandMark/>
    <nav>
      <button v-for="(tab,i) in tabs" :key="tab.name" :class="{selected:i===current}" @click="current=i">
        <component :is="tab.icon"/>
        {{tab.name}}
      </button>
    </nav>
    <PatientArchive/>
    <footer><div class="row"><FlaskConical/> 研究仿真 · v1.0</div><small>仅供联调，禁止人体使用</small></footer>
  </aside>
  <main>
    <LiveLinkPanel/>
    <div class="notice" v-if="!online">正在连接本机信号桥，请确认已启动「启动信号解码桥.command」。</div>
    <form class="notice danger row" v-if="live?.safety.latched" @submit.prevent="control('clear-estop',operator);operator=''">
      急停已锁存 · 输出已停用
      <input required v-model="operator" placeholder="操作员编号">
      <button :disabled="!online">确认停机并解锁</button>
    </form>
    <div class="notice row danger" v-if="error">
      {{error}}
      <button class="icon" @click="error=''"><X/></button>
    </div>
    <div class="workspace" v-if="config&&live"><component :is="tabs[current].view"/></div>
  </main>
</template>
