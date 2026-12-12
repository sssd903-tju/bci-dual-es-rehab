<script setup lang="ts">
import { computed, onActivated, ref } from 'vue'
import { RefreshCw } from 'lucide-vue-next'
import { historyRows as rows, patient, refreshHistory } from '../services/consoleStore'
import { modeNames, phaseNames, sideName, type Snapshot } from '../types/protocol'
defineProps<{data:Snapshot}>()
const id=ref('')
const detail=computed(()=>rows.value.find(s=>s.session_id===id.value)||rows.value[0])
const total=computed(()=>rows.value.reduce((a,r)=>a+r.duration_s,0))
onActivated(refreshHistory)
</script>
<template>
  <section class="view">
    <div class="heading"><h1>康复训练记录</h1><button @click="refreshHistory"><RefreshCw/>刷新记录</button></div>
    <div class="kpis">
      <section class="panel">训练次数<strong>{{rows.length}}</strong></section>
      <section class="panel">累计时长（分钟）<strong>{{(total/60).toFixed(1)}}</strong></section>
      <section class="panel">累计刺激组数<strong>{{rows.reduce((a,r)=>a+r.trains,0)}}</strong></section>
    </div>
    <section class="panel stack">
      <h2>{{patient?.name||'未选择患者'}} · 训练列表</h2>
      <div class="scroll" v-if="rows.length"><table>
        <thead><tr><th>开始时间</th><th>模式</th><th>时长 (s)</th><th>刺激组数</th><th>意图命中 / 得气均值</th><th>状态</th></tr></thead>
        <tbody><tr v-for="r in rows" :key="r.session_id" :class="{current:detail===r}" @click="id=r.session_id">
          <td><button class="plain">{{new Date(r.started_at).toLocaleString('zh-CN',{hour12:false})}}</button></td>
          <td>{{modeNames[r.mode]}}</td><td>{{r.duration_s}}</td><td>{{r.trains}}</td>
          <td>{{r.mode==='mi_fes'?r.mi_hits:r.mean_deqi?.toFixed(3)??'—'}}</td><td>{{phaseNames[r.state]}}</td>
        </tr></tbody>
      </table></div>
      <div v-else class="empty">该档案暂无训练记录</div>
    </section>
    <section class="panel stack" v-if="detail">
      <div class="row"><h2>训练详情</h2><small>{{detail.session_id}}</small></div>
      <div class="metrics">
        <div>训练时姓名<b>{{detail.patient_name}}</b></div>
        <div>采样点 / 消隐点<b>{{detail.samples}} / {{detail.blanked_samples}}</b></div>
        <template v-if="detail.mode==='teas_deqi'">
          <div>穴位组合<b>{{detail.acupoints.join('、')||'—'}}</b></div>
          <div>评估次数 / 得气峰值<b>{{detail.assessments}} / {{detail.peak_deqi?.toFixed(3)??'—'}}</b></div>
        </template>
        <div v-else>训练侧 / 意图命中<b>{{sideName(detail.target_side)}} · {{detail.mi_hits}} 次</b></div>
      </div>
    </section>
  </section>
</template>
