<script setup lang="ts">
import { computed, ref, useId, watch } from 'vue'
import { Brain } from 'lucide-vue-next'
import type { Snapshot, Mode, Side } from '../types/protocol'
import { rms } from '../services/signal'

const props=defineProps<{data:Snapshot,mode:Mode,side:Side,matches:boolean}>()
const sites=[
  ['Fz',150,48,'额中线'],['FCz',150,82,'额中央区'],
  ['C3',100,116,'左感觉运动区'],['Cz',150,116,'中央区'],['C4',200,116,'右感觉运动区'],
  ['CP3',109,155,'左中央顶区'],['CP4',191,155,'右中央顶区'],['Pz',150,185,'顶中线']
] as const
const arcs=['M150 48 Q78 119 150 185','M150 82 Q83 84 109 155','M150 82 Q217 84 191 155','M100 116 Q150 169 200 116']
const id=useId()
const colors=['primary','teal','danger']
const mi=computed(()=>props.mode==='mi_fes')
const target=computed(()=>mi.value?props.side==='right'?'C3':'C4':'Fz')
const pinned=ref(''),hover=ref('')
watch(target,()=>{pinned.value='';hover.value=''})
const scores=computed(()=>props.matches?props.data.teas_deqi.sub_scores:null)
const connectivity=computed(()=>scores.value?.functional_connectivity??0)
const nodes=computed(()=>sites.map(([name,x,y,zone])=>{
  const frame=props.data.eeg_frame
  const value=props.matches?rms(frame.samples_uv[frame.channels.indexOf(name)]):null
  const bad=props.data.hardware.bad_channels.includes(name)
  const focus=mi.value && target.value===name
  const decoder=props.data.mi_fes
  const frontal=['Fz','FCz','Cz'].includes(name)
  const theta=frontal?scores.value?.theta_engagement??0:0
  const mu=['Fz','FCz','Pz'].includes(name)?0:scores.value?.somatosensory_mu_mod??0
  const strength=mi.value
    ? focus && props.matches?Math.min(1,decoder.confidence/decoder.threshold):0
    : Math.max(theta,mu)
  const tone=bad?'danger':(focus && strength<1)||(!mi.value&&frontal)?'primary':'teal'
  return {name,x,y,zone,value,bad,focus,strength,theta,mu,tone,color:'var(--'+tone+')'}

}))
const current=computed(()=>nodes.value.find(n=>n.name===(hover.value||pinned.value||target.value))!)
</script>
<template>
  <section class="panel studio-card topo">
    <div class="row"><Brain/><h2>皮层活动地形图</h2><small class="push">10–20 · 8 CH</small></div>
    <svg class="illustration" viewBox="0 0 300 224" aria-label="头顶视图，选择电极查看通道信息">
      <defs>
        <clipPath :id="id+'scalp'"><ellipse cx="150" cy="116" rx="93" ry="99"/></clipPath>
        <radialGradient :id="id"><stop stop-color="#fff"/><stop offset="1" stop-color="#eaf2f9"/></radialGradient>
        <radialGradient v-for="color in colors" :id="id+color">
          <stop offset=".35" :stop-color="'var(--'+color+')'"/><stop offset="1" :stop-color="'var(--'+color+')'" stop-opacity="0"/>
        </radialGradient>
      </defs>
      <g fill="#f1f6fb" stroke="#8faac2" stroke-width="1.6">
        <path d="M136 19 148 5Q150 3 152 5L164 19"/>
        <path v-for="flip in [false,true]" :transform="flip?'translate(300) scale(-1 1)':undefined" d="M60 95Q42 87 45 112T60 137M53 103q-5 3-1 14"/>
        <ellipse cx="150" cy="116" rx="94" ry="100" :fill="'url(#'+id+')'"/>
      </g>
      <g v-for="flip in [false,true]" :transform="flip?'translate(300) scale(-1 1)':undefined" fill="none" stroke="#c6d8e7" stroke-width="1.15" stroke-linecap="round">
        <path d="M145 42Q143 20 120 35Q99 35 93 49Q77 56 76 78Q62 86 69 105Q59 124 73 140Q70 163 89 172Q93 188 111 190Q136 212 145 190Z" fill="#f7fbfe"/>
        <path d="M93 49q13 2 16 13t12 9m-45 7q21-13 30 7t17 10m-54 10q11-14 18-13m33-57q-8 16 4 22t8 17m13 7q-24 0-15 28M73 140q4-14 20-6t19-12m-23 50q-5-17 14-23m8 41q-1-14 14-18t9-21q-7-13 11-20m-31 47q-3-12 5-19t2-20m-35-58q2-9 10-10m32 114q8-2 7-10"/>
      </g>
      <path d="M150 16V216M56 105C85 88 114 142 150 120S209 134 244 105" stroke="#8aa5be" stroke-dasharray="4 4" fill="none"/>
      <g :clip-path="'url(#'+id+'scalp)'">
        <circle v-for="n in nodes" :key="n.name+'-halo'" :cx="n.x" :cy="n.y" :r="29+10*n.strength"
        :fill="'url(#'+id+n.tone+')'"
        :opacity=".09+Math.min(.32,(n.value??0)/58)+n.strength*.18" class="smooth" pointer-events="none"/>
      </g>
      <g v-if="!mi" fill="none" stroke="var(--teal)">
        <path v-for="arc in arcs" :d="arc" class="smooth" :stroke-opacity=".3+.7*connectivity" :stroke-width="1+4*connectivity"/>
      </g>
      <g v-if="!mi" font-size="12" font-weight="600">
        <text x="8" y="23" fill="var(--primary)">θ 额中线</text>
        <text x="292" y="23" text-anchor="end" fill="var(--teal)">μ 体感</text>
      </g>
      <g fill="var(--muted)" font-size="13" text-anchor="middle"><text x="25" y="120">L</text><text x="275" y="120">R</text></g>
      <g v-for="n in nodes" :key="n.name" :transform="'translate('+n.x+' '+n.y+')'" role="button" tabindex="0"
        class="node" :aria-label="n.name+' '+n.zone+(n.bad?' 异常':'')" :aria-pressed="n.name===(pinned||target)"
        @mouseenter="hover=n.name" @mouseleave="hover=''" @focus="hover=n.name" @blur="hover=''"
        @click="pinned=n.name" @keydown.enter.space.prevent="pinned=n.name">
        <g v-if="!mi && n.name==='Cz' && n.strength && !n.bad" fill="none">
          <path d="M-16.4 0a16.4 16.4 0 0 1 32.8 0" stroke="var(--primary)" :stroke-width="1+2.4*n.theta" class="smooth"/>
          <path d="M-16.4 0a16.4 16.4 0 0 0 32.8 0" stroke="var(--teal)" :stroke-width="1+2.4*n.mu" class="smooth"/>
        </g>
        <circle v-else-if="n.focus||n.bad||n.strength" r="16.4" fill="none" :stroke="n.color" :stroke-width="n.bad?3:1.3+2.4*n.strength" class="smooth"/>
        <circle r="13.6" :fill="current===n||n.focus||n.bad?n.color:'white'" :stroke="current===n||n.focus||n.bad||n.strength?n.color:'#8facbf'" stroke-width="1.4" class="smooth"/>
        <text y="4" text-anchor="middle" font-size="11.7" font-weight="600" :fill="current===n||n.focus||n.bad?'white':'var(--primary)'">{{n.name}}</text>
        <g v-if="n.bad"><circle cx="14" cy="-11" r="7" fill="var(--danger)"/><text x="12" y="-7" fill="white">!</text></g>
      </g>
    </svg>
    <div class="readings">
      <div>通道<b>{{current.name}}</b></div><div>RMS · µV<b>{{current.value?.toFixed(2)??'—'}}</b></div>
      <div>功能区<b>{{current.zone}}</b></div>
      <div>状态<b :class="current.bad?'red':current.value!==null?'ok':''">{{current.bad?'异常':current.value===null?'待机':data.engine.running?'正常':'末帧'}}</b></div>
    </div>
  </section>
</template>
<style scoped>
.node {cursor:pointer}
.smooth {transition:all .2s ease-out}
</style>
