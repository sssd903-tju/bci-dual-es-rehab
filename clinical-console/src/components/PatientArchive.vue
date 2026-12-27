<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { patient, patients, gestures, historyRows, locked, select, savePatient, live } from "../services/consoleStore";
import type { Patient } from "../types/protocol";

const draft = ref<Patient>();
const picker = ref<HTMLDetailsElement>();
const showArchived = ref(false);
const activePatients = computed(() => patients.value.filter(p => !p.archived));
const archivedCount = computed(() => patients.value.length - activePatients.value.length);
const trainingDays = computed(() => new Set(historyRows.value.map(row => row.started_at.slice(0, 10))).size);

function closeEditor() {
  draft.value = undefined;
  if (picker.value) picker.value.open = false;
}
watch(() => live.value?.running, running => { if (running) closeEditor(); });

function editPatient(p?: Patient) {
  if (picker.value) picker.value.open = false;
  draft.value = p ? { ...p } : {
    patient_id: "", name: "", affected_side: "right", fma_ue: 0, mas: "0",
    notes: "", archived: false, tcm_syndrome: "", default_gesture: "hand_open"
  };
}

function selectPatient(p: Patient) {
  closeEditor();
  if (p.archived) editPatient(p);
  else select(p);
}

async function save(archived = false) {
  const p = draft.value;
  if (p && await savePatient({ ...p, name: p.name.trim(), archived })) closeEditor();
}
</script>

<template>
  <section class="nav-section archive-section" aria-label="患者档案" @keydown.esc="closeEditor">
    <div class="row-between archive-heading">
      <span class="nav-caption">患者档案</span>
      <div class="row">
        <button class="text-action" title="编辑当前档案" aria-label="编辑当前档案"
          :aria-expanded="!!draft?.patient_id" :disabled="locked || !patient"
          @click="draft?.patient_id ? closeEditor() : editPatient(patient)">编辑</button>
        <button class="text-action" title="新建患者档案" aria-label="新建患者档案"
          :aria-expanded="draft?.patient_id === ''" :disabled="locked"
          @click="draft?.patient_id === '' ? closeEditor() : editPatient()">新建</button>
      </div>
    </div>
    <details v-show="!draft" ref="picker" class="patient-picker">
      <summary :title="patient?.patient_id">
        <span class="patient-switcher-name">{{ patient?.name ?? "选择患者" }}</span>
        <span v-if="patient" class="patient-side">{{ patient.affected_side === 'left' ? '左侧' : '右侧' }}</span>
      </summary>
      <button v-if="archivedCount" class="archive-toggle" :aria-expanded="showArchived" @click="showArchived = !showArchived">
        {{ showArchived ? "收起已归档" : "查看已归档" }} ({{ archivedCount }})
      </button>
      <div class="patient-list">
        <template v-for="p in showArchived ? patients : activePatients" :key="p.patient_id">
          <button v-if="p.patient_id !== patient?.patient_id" class="patient-list-item" :disabled="locked" @click="selectPatient(p)">
            <span class="patient-switcher-name">{{ p.name }}{{ p.archived ? " · 已归档" : "" }}</span>
            <span class="patient-side">{{ p.affected_side === 'left' ? '左侧' : '右侧' }}</span>
            <small>{{ p.patient_id }} · FMA-UE {{ p.fma_ue }} · MAS {{ p.mas }}</small>
          </button>
        </template>
      </div>
    </details>
    <div v-if="patient && !draft" class="patient-metrics">
      <span>{{ patient.patient_id }} · {{ patient.tcm_syndrome || "未填写证型" }}</span>
      <span>FMA-UE {{ patient.fma_ue }} / 66 · MAS {{ patient.mas }}</span>
      <span>训练 {{ trainingDays }} 天 · {{ historyRows.length }} 次</span>
    </div>
    <p v-if="live?.running" class="protocol-note" role="status">训练中，档案已锁定</p>
    <Transition name="profile">
      <form v-if="draft" class="sidebar-create-box profile-edit" @submit.prevent="save($event.submitter?.getAttribute('value') === 'archive')">
        <label>姓名<input v-model="draft.name" class="input" required maxlength="24" placeholder="仅用虚构姓名" /></label>
        <label>患侧<select v-model="draft.affected_side" class="select"><option value="left">左侧</option><option value="right">右侧</option></select></label>
        <label>FMA-UE (0–66)<input v-model.number="draft.fma_ue" type="number" min="0" max="66" required class="input" /></label>
        <label>MAS<select v-model="draft.mas" class="select">
          <option v-for="grade in ['0','1','1+','2','3','4']" :key="grade">{{ grade }}</option>
        </select></label>
        <label>中医证型<input v-model="draft.tcm_syndrome" class="input" maxlength="32" /></label>
        <label>默认手势<select v-model="draft.default_gesture" class="select">
          <option v-for="g in gestures" :key="g.id" :value="g.id">{{ g.name }}</option>
        </select></label>
        <label>备注<textarea v-model="draft.notes" class="input" rows="2" maxlength="500"></textarea></label>
        <div class="row">
          <button class="btn" type="submit" :disabled="locked || !draft.name.trim()">{{ draft.archived ? '恢复' : '保存' }}</button>
          <button class="btn" type="button" @click="closeEditor">取消</button>
          <button v-if="draft.patient_id && !draft.archived" class="btn" type="submit" value="archive"
            :disabled="locked || !draft.name.trim() || activePatients.length <= 1">归档</button>
        </div>
      </form>
    </Transition>
  </section>
</template>

<style scoped>
.patient-switcher-name { min-width: 0; overflow-wrap: anywhere; }
.patient-picker summary::after { content: "展开"; flex: none; font-size: var(--fs-meta); font-weight: 500; color: var(--primary); }
.patient-picker[open] summary::after { content: "收起"; }
.patient-picker[open] + .patient-metrics { display: none; }
.patient-list-item:disabled { color: var(--muted); }
.patient-metrics {
  display: grid;
  gap: 4px;
  padding-block: 8px;
  color: var(--ink-secondary);
  font-size: var(--fs-meta);
  overflow-wrap: anywhere;
}
.archive-section .protocol-note { font-size: var(--fs-meta); }
.profile-enter-active, .profile-leave-active { transition: opacity .22s var(--ease), transform .24s var(--ease), max-height .3s var(--ease); }
.profile-enter-from, .profile-leave-to { opacity: 0; transform: translateY(-4px); max-height: 0; }
.profile-edit { display: grid; grid-template-columns: minmax(112px, 1.5fr) minmax(0, 1fr); }
.profile-edit > label:not(:nth-child(3), :nth-child(4)) {
  grid-column: 1 / -1;
  grid-template-columns: 54px minmax(0, 1fr);
  align-items: center;
}
.profile-edit > .row { grid-column: 1 / -1; }
.profile-edit :is(.input,.btn,.select) { padding-inline: 8px; }
.profile-edit textarea.input { height: 48px; padding-block: 4px; resize: vertical; }
.profile-edit .row { gap: 4px; }
.profile-edit .btn { flex: 1; }
.profile-edit label { min-width: 0; display: grid; gap: 4px; }
@media (max-height: 860px) {
  :global(.sidebar:has(.profile-edit) nav) { padding-block: 8px; }
  :global(.sidebar:has(.profile-edit) .nav-item) { min-height: 32px; padding-block: 4px; }
  :global(.sidebar:has(.profile-edit) .sidebar-bottom) { gap: 8px; padding-block: 8px; }
  :global(.sidebar:has(.profile-edit) .sidebar-status) { gap: 4px; }
  .archive-section:has(.profile-edit) { padding-block: 6px; gap: 4px; }
  .profile-edit { gap: 6px; }
  .profile-edit :is(input, select, .btn) { height: 28px; }
  .profile-edit textarea.input { height: 38px; }
}
</style>
