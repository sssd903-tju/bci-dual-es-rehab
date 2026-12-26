<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue';
import { Activity } from 'lucide-vue-next';
const visible = ref(true);
let timer: number;
onMounted(() => timer = window.setTimeout(() => visible.value = false, 720));
onUnmounted(() => clearTimeout(timer));
</script>

<template>
  <button v-if="visible" class="splash" @click="visible=false">
    <Activity/>
    知行康伴
    <small>运动想象训练系统 · 点击跳过</small>
  </button>
</template>
