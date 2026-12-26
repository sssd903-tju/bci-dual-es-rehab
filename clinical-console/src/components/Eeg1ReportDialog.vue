<script setup lang="ts">
import { ref, watch, computed, onUnmounted } from 'vue';
import { report as r, percent } from '../services/consoleStore';
const order = ['theta', 'mu', 'beta', 'emg'] as const;
const modal = ref<HTMLDialogElement>();
const ch = computed(() => r.value?.affected_side === 'left' ? 'C4' : 'C3');
watch(r, v => { if (v)
  modal.value?.showModal(); }, { flush: 'post' });
onUnmounted(() => r.value = undefined);
</script>

<template>
  <dialog ref="modal" @close="r=undefined">
    <div class="vertical" v-if="r">
      <div class="row between"><h1>EEG1 检查报告</h1><button @click="modal?.close()">关闭</button></div>
      <small>{{r.patient_id}}　{{r.session_id}}</small>
      <table>
        <thead>
          <tr>
            <th>检查窗</th>
            <th v-for="b in ['θ','μ','β','EMG']">{{ch}} · {{b}} (μV²)</th>
            <th>BSI</th>
            <th>质量</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(s,i) in [r.eeg0_summary,r.eeg1_summary]">
            <td>EEG{{i}}</td>
            <td v-for="key in order">{{s.bandpowers[key][ch].toFixed(2)}}</td>
            <td>{{s.bsi.toFixed(3)}}</td>
            <td>{{percent(s.quality)}}</td>
          </tr>
        </tbody>
      </table>
      <div class="pairs">
        <span>对侧 μ 变化　{{r.delta_eeg1_minus_eeg0.contralateral_mu_change_db.toFixed(2)}} dB</span>
        <span>平均 ERD　{{r.mi_fes_metrics.mean_erd_db.toFixed(2)}} dB</span>
        <span>疲劳斜率　{{r.mi_fes_metrics.fatigue_slope.toFixed(3)}} dB / 次</span>
        <span>模拟刺激　{{r.mi_fes_metrics.trains_delivered}} 串</span>
      </div>
      <details>
        <summary>Mode B 交接文件 · eeg1_handoff.json</summary>
        <pre>{{JSON.stringify(r,null,2)}}</pre>
      </details>
      <small>{{r.downstream_teas_hint.note}}</small>
    </div>
  </dialog>
</template>
