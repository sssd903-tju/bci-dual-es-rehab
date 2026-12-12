<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import BrandMark from './BrandMark.vue'
const props=defineProps<{urgent:boolean}>()
const visible=ref(!props.urgent)
watch(()=>props.urgent,urgent=>{if(urgent)dismiss()})
let timer:number
function dismiss(){
  visible.value=false
  window.clearTimeout(timer)
  window.removeEventListener('keydown',dismiss)
}
onMounted(()=>{
  timer=window.setTimeout(dismiss,700)
  window.addEventListener('keydown',dismiss)
})
onUnmounted(dismiss)
</script>
<template>
  <Transition name="fade">
    <div v-if="visible" class="splash" role="status" @click="dismiss">
      <BrandMark/><strong>智针脑康</strong><p>中西医融合双模式脑控电刺激卒中康复工作台</p>
    </div>
  </Transition>
</template>
<style scoped>
.splash {position:fixed;inset:0;background:var(--rail);display:grid;place-content:center;justify-items:center;gap:12px;z-index:10}
svg {width:72px}
strong {font-size:32px;letter-spacing:.12em}
p {color:var(--muted);letter-spacing:.06em}
.fade-leave-active {transition:opacity .2s ease-out;pointer-events:none}
.fade-leave-to {opacity:0}
</style>
