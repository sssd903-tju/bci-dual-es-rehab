<script setup lang="ts">
import { ref } from 'vue';
import { FolderOpen, Plus, Archive, ArchiveRestore } from 'lucide-vue-next';
import { patient, patients, patientId, select, savePatient, gestures, locked, error } from '../services/consoleStore';
import type { Patient } from '../types/protocol';
const modal = ref<HTMLDialogElement>(), draft = ref<Patient>();

function edit(p?: Patient) {
  draft.value = p ? { ...p } : { patient_id: '', name: '', affected_side: 'right', fma_ue: 0, mas: '0', tcm_syndrome: '', notes: '', archived: false, default_gesture: 'hand_open' };
  modal.value?.showModal();
}

async function save() {
  if (draft.value && await savePatient(draft.value))
    modal.value?.close();
}

function change(e: Event) {
  const p = patients.value.find(p => p.patient_id === (e.target as HTMLSelectElement).value);
  if (p)
    select(p);
}
</script>

<template>
  <section class="archive">
    <div class="row">
      <h3>患者档案</h3>
      <div class="grow"/>
      <button class="icon" :disabled="locked" title="管理档案" @click="edit(patient)"><FolderOpen/></button>
    </div>
    <select :disabled="locked" aria-label="当前患者" :value="patientId" @change="change">
      <option v-for="p in patients.filter(p=>!p.archived)" :value="p.patient_id">{{p.name}}</option>
    </select>
    <template v-if="patient">
      <div class="row between">
        <small>{{patient.patient_id}}</small>
        <b>{{patient.affected_side==='left'?'左':'右'}}侧患肢</b>
      </div>
      <div class="row between"><small>FMA-UE</small><b>{{patient.fma_ue}} / 66</b></div>
      <div class="row between"><small>MAS</small><b>{{patient.mas}} 级</b></div>
      <div class="row between"><small>证型</small><b>{{patient.tcm_syndrome||'—'}}</b></div>
    </template>
    <button :disabled="locked" @click="edit()"><Plus/>新建档案</button>
  </section>
  <dialog ref="modal">
    <form v-if="draft" @submit.prevent="save">
      <div class="row between">
        <h2>档案管理</h2>
        <button type="button" @click="modal?.close()">关闭</button>
      </div>
      <div class="row wrap">
        <button type="button" v-for="p in patients" :class="{selected:p.patient_id===draft.patient_id}" @click="draft={...p}">
          {{p.name}}

          {{p.archived?'· 已归档':''}}
        </button>
      </div>
      <div class="pairs">
        <label>姓名（仅虚构数据）<input required v-model="draft.name" maxlength="24"></label>
        <label>
          患侧
          <select v-model="draft.affected_side">
            <option value="left">左侧</option>
            <option value="right">右侧</option>
          </select>
        </label>
        <label>FMA-UE<input required type="number" min="0" max="66" v-model.number="draft.fma_ue"></label>
        <label>
          MAS
          <select v-model="draft.mas"><option v-for="m in ['0','1','1+','2','3','4']">{{m}}</option></select>
        </label>
        <label>中医证型<input v-model="draft.tcm_syndrome" maxlength="32"></label>
        <label>
          默认手势
          <select v-model="draft.default_gesture">
            <option v-for="g in gestures" :value="g.id">{{g.name}}</option>
          </select>
        </label>
      </div>
      <label>备注<textarea v-model="draft.notes" maxlength="500"></textarea></label>
      <p v-if="error" class="danger">{{error}}</p>
      <div class="row between">
        <button type="button" v-if="draft.patient_id" @click="draft.archived=!draft.archived">
          <ArchiveRestore v-if="draft.archived"/>
          <Archive v-else/>
          {{draft.archived?'已归档 · 恢复':'归档'}}
        </button>
        <button :disabled="locked" class="primary">保存档案</button>
      </div>
    </form>
  </dialog>
</template>
