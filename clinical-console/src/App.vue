<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { Activity, Archive, ArchiveRestore, ClipboardList, FolderHeart, LayoutDashboard, Pencil, Plus, Radio, Settings2, X } from 'lucide-vue-next'
import { busy, startConsole, connected, disconnect, error, patient, patients, refreshHistory, savePatient, selected, snapshot } from './services/consoleStore'
import { parsePoints, sideName, type PatientProfile, type Side } from './types/protocol'
import { standby } from './services/standby'
import BrandMark from './components/BrandMark.vue'
import StartupSplash from './components/StartupSplash.vue'
import LiveLinkPanel from './components/LiveLinkPanel.vue'
import SessionControlView from './views/SessionControlView.vue'
import SignalCalibrationView from './views/SignalCalibrationView.vue'
import ClinicalHistoryView from './views/ClinicalHistoryView.vue'
import ConsoleSettingsView from './views/ConsoleSettingsView.vue'

const pages = [
  {title:'双模式控制台', icon:LayoutDashboard, view:SessionControlView},
  {title:'脑电信号与校准', icon:Activity, view:SignalCalibrationView},
  {title:'康复训练记录', icon:ClipboardList, view:ClinicalHistoryView},
  {title:'系统与硬件设置', icon:Settings2, view:ConsoleSettingsView},
]
const tab = ref(0)
const workspace=ref<HTMLElement>()
watch(tab,()=>workspace.value?.scrollTo(0,0))
const archived = ref(false)
const filtered = computed(()=>patients.value.filter(p=>p.archived === archived.value))
const active = computed(()=>snapshot.value?.engine.running)
const dialog = ref<HTMLDialogElement>()
const editing = ref('')
const message = ref('')
const empty = ()=>({name:'',affected_side:'right' as Side, fma_ue:null as number|null|'',
  mas:'' as PatientProfile['mas'],tcm_syndrome:'',points:'',notes:''})
const draft = ref(empty())
function edit(p?:PatientProfile) {
  editing.value = p?.id || ''
  draft.value = p ? {name:p.name,affected_side:p.affected_side,fma_ue:p.fma_ue,mas:p.mas,
    tcm_syndrome:p.tcm_syndrome,points:p.acupoint_preset.join('，'),notes:p.notes} : empty()
  message.value = ''
  dialog.value?.showModal()
}
async function save() {
  const {points,fma_ue,...rest} = draft.value
  try {
    await savePatient({...rest,fma_ue:fma_ue === '' ? null : fma_ue,acupoint_preset:parsePoints(points)},editing.value)
    archived.value = !!patient.value?.archived
    dialog.value?.close()
  } catch (e) { message.value = String(e) }
}
async function archive(p:PatientProfile) {
  if (!p.archived && !confirm('归档「'+p.name+'」？已有训练记录将保留。')) return
  try {
    await savePatient({archived:!p.archived},p.id)
    archived.value = !p.archived
  } catch (e) {error.value=String(e)}
}
function toggleList() {
  archived.value = !archived.value
  selected.value = filtered.value[0]?.id || ''
}
watch(selected,refreshHistory)
watch(active, running=>{if(running) {archived.value=false; dialog.value?.close()}})
onMounted(startConsole)
onUnmounted(disconnect)
</script>

<template>
  <div class="shell tabular">
    <StartupSplash :urgent="!!active || !!snapshot?.hardware.estop_latched"/>
    <aside>
      <div class="brand"><BrandMark/><div><strong>智针脑康</strong><small>中西医双模式工作台</small></div></div>
      <nav>
        <button v-for="(page,i) in pages" :key="i" :aria-current="tab===i?'page':undefined" :class="{selected:tab===i}" @click="tab=i">
          <component :is="page.icon"/>{{page.title}}
        </button>
      </nav>
      <div class="archive-title row"><FolderHeart/>患者档案
        <button class="icon push" title="新建患者" :disabled="active || busy || !connected" @click="edit()"><Plus/></button>
      </div>
      <div v-if="active" class="banner">训练中 · {{snapshot?.engine.patient_name}}</div>
      <div class="patients">
        <button v-for="p in filtered" :key="p.id" :disabled="active" :class="{current:selected===p.id}" @click="selected=p.id">
          <span class="avatar">{{p.name.slice(0,1)}}</span>
          <span><b>{{p.name}}</b><small>{{p.id}} · {{sideName(p.affected_side)}}</small></span>
        </button>
        <p v-if="!filtered.length" class="muted">{{connected?'暂无档案':'等待连接'}}</p>
        <section v-if="patient" class="profile">
          <div class="row"><span class="badge">{{patient.tcm_syndrome || '未辨证'}}</span></div>
          <div class="row">FMA-UE <b>{{patient.fma_ue ?? '—'}}</b><span class="push">MAS</span><b>{{patient.mas || '—'}}</b></div>
          <small v-if="patient.notes">{{patient.notes}}</small>
          <div class="row">
            <button :disabled="active||busy||!connected" @click="edit(patient)"><Pencil/>编辑</button>
            <button :disabled="active||busy||!connected" @click="archive(patient)">
              <ArchiveRestore v-if="patient.archived"/><Archive v-else/>{{patient.archived?'恢复':'归档'}}
            </button>
          </div>
        </section>
      </div>
      <button class="plain" :disabled="active" @click="toggleList"><Archive/>{{archived?'返回在用档案':'已归档患者'}}</button>
      <footer><Radio :class="connected?'ok':'warn'"/> <b :class="connected?'ok':'warn'">{{connected?'桥服务已连接':'正在重连'}}</b><small class="push">v0.2.0</small></footer>
    </aside>
    <main>
      <LiveLinkPanel/>
      <div ref="workspace" class="workspace">
        <div v-if="error" class="alert row" role="alert">{{error}}<button class="icon push" aria-label="关闭提示" @click="error=''"><X/></button></div>
        <div v-if="!connected" class="notice row" role="status"><Radio/>
          {{snapshot?'连接中断 · 当前显示断开前的数据':'等待桥服务连接 · 仅预览默认配置，无实时数据'}}
          <button v-if="tab!==3" class="plain push" @click="tab=3">检查桥服务地址</button>
        </div>
        <KeepAlive><component :key="tab" :is="pages[tab].view" :data="snapshot ?? standby"/></KeepAlive>
        <div class="footnote">科研模拟 · 合成脑电与虚拟刺激器 · 禁止用于患者治疗</div>
      </div>
    </main>
    <dialog ref="dialog">
      <form @submit.prevent="save">
        <div class="row"><h2>{{editing?'编辑':'新建'}}患者档案</h2><button type="button" class="icon push" aria-label="关闭档案" @click="dialog?.close()"><X/></button></div>
        <div class="fields">
          <label>姓名或代号<input required v-model.trim="draft.name" placeholder="请输入模拟代号"></label>
          <label>患侧<select v-model="draft.affected_side"><option value="left">左侧</option><option value="right">右侧</option></select></label>
          <label>FMA-UE<input type="number" step="any" min="0" max="66" v-model.number="draft.fma_ue" placeholder="0–66"></label>
          <label>MAS<select v-model="draft.mas"><option v-for="m in ['', '0','1','1+','2','3','4']" :value="m">{{m||'未评定'}}</option></select></label>
        </div>
        <label>中医证型<input v-model="draft.tcm_syndrome" list="syndromes"><datalist id="syndromes"><option v-for="s in ['气虚血瘀证','风痰阻络证','肝阳上亢证']">{{s}}</option></datalist></label>
        <label>穴位预设<input v-model="draft.points" placeholder="合谷 LI4，曲池 LI11，内关 PC6"></label>
        <label>备注<textarea v-model="draft.notes" rows="2"/></label>
        <div v-if="message" class="alert">{{message}}</div>
        <button class="primary" :disabled="busy||!connected||active">保存档案</button>
      </form>
    </dialog>
  </div>
</template>
