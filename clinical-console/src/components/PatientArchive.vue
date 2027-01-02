<script setup lang="ts">
import { computed, nextTick, ref, watch } from "vue";
import { patient, patients, gestures, historyRows, locked, select, savePatient, live, online, error } from "../services/consoleStore";
import type { Patient } from "../types/protocol";

const draft = ref<Patient>();
const editor = ref<HTMLDialogElement>();
const saving = ref(false);
const saveError = ref("");
const picker = ref<HTMLDetailsElement>();
const showArchived = ref(false);
const activePatients = computed(() => patients.value.filter(p => !p.archived));
const archivedCount = computed(() => patients.value.length - activePatients.value.length);
const trainingDays = computed(() => new Set(historyRows.value.map(row => row.started_at.slice(0, 10))).size);

function closePicker() {
  if (picker.value) picker.value.open = false;
}
watch(() => live.value?.running, running => {
  if (running) {
    editor.value?.close();
    closePicker();
  }
});

async function editPatient(p?: Patient) {
  saveError.value = "";
  draft.value = p ? { ...p } : {
    patient_id: "", name: "", affected_side: "right", fma_ue: 0, mas: "0",
    notes: "", archived: false, tcm_syndrome: "", default_gesture: "hand_open"
  };
  await nextTick();
  editor.value?.showModal();
}

function selectPatient(p: Patient) {
  if (p.archived) return editPatient(p);
  select(p);
  closePicker();
}

async function save(archived = false) {
  const p = draft.value;
  if (!p || locked.value) return;
  saving.value = true;
  saveError.value = "";
  try {
    if (await savePatient({ ...p, name: p.name.trim(), archived })) {
      editor.value?.close();
      closePicker();
    } else {
      saveError.value = error.value || "档案未保存，请重试";
    }
  } finally {
    saving.value = false;
  }
}
</script>

<template>
  <section class="nav-section archive-section" aria-label="患者档案" @keydown.esc="closePicker">
    <div class="row-between archive-heading">
      <span class="nav-caption">患者档案</span>
      <div class="row">
        <button class="text-action" title="编辑当前档案" aria-label="编辑当前档案"
          aria-haspopup="dialog" :disabled="locked || !patient" @click="editPatient(patient)">编辑</button>
        <button class="text-action" title="新建患者档案" aria-label="新建患者档案"
          aria-haspopup="dialog" :disabled="locked" @click="editPatient()">新建</button>
      </div>
    </div>
    <details ref="picker" class="patient-picker">
      <summary :title="patient?.patient_id">
        <span class="patient-switcher-name">{{ patient?.name ?? "选择患者" }}</span>
        <span v-if="patient" class="patient-side">{{ patient.affected_side === 'left' ? '左侧' : '右侧' }}</span>
      </summary>
      <button v-if="archivedCount" class="text-action" :aria-expanded="showArchived" @click="showArchived = !showArchived">
        {{ showArchived ? "收起已归档" : "查看已归档" }} ({{ archivedCount }})
      </button>
      <div class="patient-list">
        <template v-for="p in showArchived ? patients : activePatients" :key="p.patient_id">
          <button v-if="p.patient_id !== patient?.patient_id" class="patient-list-item" :disabled="locked"
            :aria-haspopup="p.archived ? 'dialog' : undefined" @click="selectPatient(p)">
            <span class="patient-switcher-name">{{ p.name }}{{ p.archived ? " · 已归档" : "" }}</span>
            <span class="patient-side">{{ p.affected_side === 'left' ? '左侧' : '右侧' }}</span>
            <small>{{ p.patient_id }} · FMA-UE {{ p.fma_ue }} · MAS {{ p.mas }}</small>
          </button>
        </template>
      </div>
    </details>
    <div v-if="patient" class="patient-metrics">
      <span>{{ patient.patient_id }} · {{ patient.tcm_syndrome || "未填写证型" }}</span>
      <span>FMA-UE {{ patient.fma_ue }} / 66 · MAS {{ patient.mas }}</span>
      <span>训练 {{ trainingDays }} 天 · {{ historyRows.length }} 次</span>
    </div>
    <p v-if="live?.running" class="protocol-note" role="status">训练中，档案已锁定</p>
  </section>

  <dialog v-if="draft" ref="editor" class="patient-dialog" aria-labelledby="patient-editor-title"
    @cancel="saving && $event.preventDefault()" @close="draft = undefined">
    <form @submit.prevent="save($event.submitter?.getAttribute('value') === 'archive')">
      <header class="row-between">
        <h2 id="patient-editor-title">{{ draft.archived ? '恢复患者档案' : draft.patient_id ? '编辑患者档案' : '新建患者档案' }}</h2>
        <small v-if="draft.patient_id">{{ draft.patient_id }}</small>
      </header>
      <fieldset :disabled="saving">
        <label>姓名<input v-model="draft.name" class="input" required autofocus maxlength="24" placeholder="仅用虚构姓名" /></label>
        <label>患侧<select v-model="draft.affected_side" class="select"><option value="left">左侧</option><option value="right">右侧</option></select></label>
        <label>FMA-UE (0–66)<input v-model.number="draft.fma_ue" type="number" min="0" max="66" required class="input" /></label>
        <label>MAS<select v-model="draft.mas" class="select">
          <option v-for="grade in ['0','1','1+','2','3','4']" :key="grade">{{ grade }}</option>
        </select></label>
        <label>中医证型<input v-model="draft.tcm_syndrome" class="input" maxlength="32" /></label>
        <label>默认手势<select v-model="draft.default_gesture" class="select">
          <option v-for="g in gestures" :key="g.id" :value="g.id">{{ g.name }}</option>
        </select></label>
        <label class="notes">备注<textarea v-model="draft.notes" class="input" rows="3" maxlength="500"></textarea></label>
      </fieldset>
      <p v-if="!online" class="status-text warn" role="status">信号桥已断开，重连后可保存</p>
      <p v-else-if="saveError" class="status-text fault" role="alert">{{ saveError }}</p>
      <footer class="row">
        <button class="btn" type="button" :disabled="saving" @click="editor?.close()">取消</button>
        <button class="btn btn-primary" type="submit" :disabled="locked || !draft.name.trim()">
          {{ draft.archived ? '恢复' : '保存' }}
        </button>
        <!-- Keep Save first in submit order so pressing Enter never archives a patient. -->
        <button v-if="draft.patient_id && !draft.archived" class="text-action archive-action" type="submit" value="archive"
          :disabled="locked || !draft.name.trim() || activePatients.length <= 1">归档</button>
      </footer>
    </form>
  </dialog>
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
.patient-dialog {
  width: min(488px, calc(100% - 32px));
  box-shadow: 0 16px 48px rgb(15 23 42 / 14%);
}
.patient-dialog header { padding: 20px 24px 0; }
.patient-dialog small { color: var(--muted); overflow-wrap: anywhere; }
.patient-dialog fieldset {
  min-width: 0;
  margin: 0;
  border: 0;
  padding: 20px 24px;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px 16px;
}
.patient-dialog label { display: grid; gap: 6px; min-width: 0; color: var(--ink-secondary); }
.notes { grid-column: 1 / -1; }
.notes textarea { height: auto; resize: vertical; padding-block: 6px; }
.patient-dialog p { margin: 0 24px 16px; overflow-wrap: anywhere; }
.patient-dialog footer { padding: 16px 24px; justify-content: flex-end; border-top: 1px solid var(--line); }
.patient-dialog .btn { min-width: 80px; }
.archive-action { order: -1; margin-right: auto; }
</style>
