<script setup lang="ts">
import { onMounted } from 'vue';
import { historyRows, history, showReport, gestures, percent, live } from '../services/consoleStore';
import Eeg1ReportDialog from '../components/Eeg1ReportDialog.vue';
onMounted(history);
</script>

<template>
  <div class="heading row between"><h1>训练记录</h1><button @click="history">刷新</button></div>
  <div class="panel table-scroll">
    <table>
      <thead>
        <tr><th>开始时间</th><th>方案</th><th>目标手势</th><th>触发率</th><th>EEG1 状态</th><th>操作</th></tr>
      </thead>
      <tbody>
        <tr v-for="row in historyRows">
          <td>{{new Date(row.started_at).toLocaleString('zh-CN',{hour12:false})}}</td>
          <td><span class="badge">{{row.protocol_arm==='arm_a_active'?'A 组':'C 组 · 首段'}}</span></td>
          <td>{{gestures.find(g=>g.id===row.gesture_id)?.name}}</td>
          <td>{{row.results.length?percent(row.results.filter(v=>v.hit).length/row.results.length):'—'}}</td>
          <td :class="{good:row.ready}">{{row.ready?'已提取':'已中止'}}</td>
          <td>
            <button :disabled="!row.ready||live?.running" @click="showReport(row.session_id)">查看报告</button>
          </td>
        </tr>
      </tbody>
    </table>
    <p class="empty" v-if="!historyRows.length">当前档案暂无训练记录</p>
  </div>
  <Eeg1ReportDialog/>
</template>
