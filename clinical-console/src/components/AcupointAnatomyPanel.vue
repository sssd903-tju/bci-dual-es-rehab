<script setup lang="ts">
import { computed, useId } from 'vue'
import { Hand } from 'lucide-vue-next'
import type { Snapshot, Mode, Side } from '../types/protocol'
import { sideName } from '../types/protocol'
import { connected } from '../services/consoleStore'

const props=defineProps<{data:Snapshot,mode:Mode,side:Side,points:string[],matches:boolean}>()
const emit=defineEmits<{toggle:[point:string]}>()
const id=useId()
const mi=computed(()=>props.mode==='mi_fes')
const left=computed(()=>props.side==='left')
const live=computed(()=>props.data.engine.running)
const active=computed(()=>connected.value && live.value && !props.data.engine.paused && props.matches &&
  (mi.value?props.data.mi_fes.fes_active:props.data.engine.phase==='acupoint_stim' && props.data.hardware.output_active))
const optimal=computed(()=>active.value && props.data.teas_deqi.deqi_state==='optimal_deqi')
const cmd=computed(()=>props.matches?props.data.mi_fes.last_command:null)
const sites=[
  {name:'曲池 LI11',x:42,y:149,tx:7,ty:116},
  {name:'手三里 LI10',x:77,y:130,tx:25,ty:82},
  {name:'外关 TE5',x:156,y:107,tx:99,ty:47},
  {name:'内关 PC6',x:166,y:119,tx:142,ty:160},
  {name:'合谷 LI4',x:203,y:68,tx:162,ty:16},
  {name:'足三里 ST36',x:253,y:178,tx:208,ty:215},
]
function selected(name:string){
  return props.points.some(p=>name===p||name.split(' ').includes(p))
}
function mirror(x:number){return left.value?300-x:x}
function toggle(name:string){if(!live.value)emit('toggle',name)}
</script>
<template>
  <section class="panel studio-card anatomy">
    <div class="row"><Hand/><h2>{{mi?'上肢肌肉刺激':'经络穴位处方'}}</h2><span class="badge push">{{sideName(side)}}上肢</span></div>
    <svg class="illustration" viewBox="0 0 300 224" :aria-label="sideName(side)+'肢体示意图'">
      <defs>
        <linearGradient :id="id+'skin'" x2="0" y2="1">
          <stop stop-color="#c8ddeb"/><stop offset=".3" stop-color="#f6fbff"/><stop offset=".68" stop-color="#e5eff7"/><stop offset="1" stop-color="#bed4e5"/>
        </linearGradient>
        <linearGradient :id="id+'muscle'" x2="1" y2=".2">
          <stop stop-color="#8fcac5"/><stop offset=".47" stop-color="#29958c"/><stop offset="1" stop-color="#b5e2db"/>
        </linearGradient>
        <radialGradient :id="id+'aura'"><stop stop-color="#0F766E" stop-opacity=".6"/><stop offset="1" stop-color="#f4b23a" stop-opacity=".08"/></radialGradient>
      </defs>
      <g :transform="left?'translate(300) scale(-1 1)':undefined">
        <!-- Dorsal projection. Keep the labels outside this group when mirroring. -->
        <g transform="rotate(-29 150 112)" stroke="#779bb5" stroke-linejoin="round" stroke-linecap="round">
          <path :fill="'url(#'+id+'skin)'" stroke-width="1.5" d="M-3 89Q14 82 36 85C51 83 69 77 90 81C121 85 151 95 181 93Q204 89 216 78L232 65Q242 61 241 70Q241 75 230 85L224 91L272 84Q282 84 280 91Q279 95 273 96L244 101L292 101Q302 103 296 110Q295 112 289 112L246 114L281 119Q291 121 287 127Q285 130 280 129L240 125L263 133Q272 138 264 142Q262 143 257 142L229 136Q212 136 194 132L178 129C148 130 109 143 77 144Q56 146 38 139Q15 141 -3 135Q-11 112 -3 89Z"/>
          <g fill="none" stroke="#9ab6c9" stroke-width="1.1">
            <path d="M8 92q20 10 33 0M11 130q23-17 44-6M39 94q-6 15 2 28M43 102q8 3 13-6M179 96q-7 18 1 29M184 99q-6 10 1 20"/>
            <path d="M181 100Q208 99 226 95M179 107Q211 108 238 104M180 111Q213 111 235 117M180 114Q212 115 233 125M181 117Q207 122 223 130M209 94Q218 92 225 82M254 91l1 5m10 9v5m-5 10-1 5m-12 7-2 5"/>
            <path d="M50 90C88 68 124 99 173 97C122 95 84 113 50 90ZM48 132C77 108 114 125 171 119Q71 150 48 132Z" fill="#bed8e9"/>
            <path d="M54 126Q86 111 140 119M59 137Q85 139 156 124M64 89Q96 85 145 97"/>
          </g>
          <g v-if="mi">
            <path d="M44 99C78 79 124 104 179 104L179 113C127 111 80 134 44 99Z" :fill="'url(#'+id+'muscle)'" stroke="#32978d"/>
            <path d="M49 100Q80 98 169 108M56 103Q96 119 171 110M61 100Q104 110 130 108" stroke="#d3f0ec" fill="none"/>
            <g v-for="x in [76,136]" :transform="'translate('+x+' 107)'">
              <g v-if="active" fill="none" stroke="var(--teal)" stroke-width="2"><circle class="pulse" r="16"/><circle class="pulse delay" r="16"/></g>
              <rect x="-13" y="-17" width="26" height="34" rx="6" fill="white" stroke="#0F4C81" stroke-width="1.4"/>
              <rect x="-10" y="-14" width="20" height="28" rx="4" fill="#dbeaf5"/>
              <circle r="6" fill="#0F4C81" stroke="white" stroke-width="2"/>
            </g>
            <circle cx="104" cy="106" r="5" fill="white" stroke="#0F766E" stroke-width="3"/>
          </g>
        </g>
        <g v-if="!mi">
          <circle cx="255" cy="165" r="33" fill="#f5f9fc" stroke="#c0d2e2" stroke-dasharray="3 3"/>
          <path d="M239 137Q237 146 240 155Q236 165 241 175L247 196Q256 200 264 196L270 172Q272 163 268 155L270 136Q255 128 239 137Z" fill="#e2eef6" stroke="#93b2c9"/>
          <path d="M245 151q11-6 18 0q1 11-8 14q-10-2-10-14M259 169l-1 23" fill="none" stroke="#9cb7cd"/>
          <path d="M42 149 Q102 106 156 107 L203 68M250 154L253 178L251 192" fill="none" stroke="var(--teal)" stroke-width="2"/>
          <path d="M119 145L166 119L210 94" stroke-dasharray="4 3" stroke="var(--primary)" stroke-width="1.6" fill="none"/>
        </g>
      </g>
      <g v-if="mi" font-size="13" font-weight="500" :text-anchor="left?'end':'start'">
        <path :transform="left?'translate(300) scale(-1 1)':undefined" d="M107 126L78 55H13M83 144L126 185H180M135 114L184 136H269" fill="none" stroke="#6089a8"/>
        <text :x="mirror(13)" y="46" fill="var(--teal)">伸腕运动点</text>
        <text :x="mirror(186)" y="128" fill="var(--primary)">电极片 02</text>
        <text :x="mirror(128)" y="177" fill="var(--primary)">电极片 01</text>
      </g>
      <g v-else v-for="s in sites" :key="s.name" role="button" :tabindex="live?-1:0" :aria-disabled="live" :aria-pressed="selected(s.name)" :aria-label="s.name"
        :class="{selectable:!live}" @click="toggle(s.name)" @keydown.enter.space.prevent="toggle(s.name)">
        <path :d="'M'+mirror(s.x)+' '+s.y+' L'+mirror(s.tx+26)+' '+(s.ty<s.y?s.ty+6:s.ty-13)" stroke="#789aae" fill="none"/>
        <circle v-if="selected(s.name)&&optimal" :cx="mirror(s.x)" :cy="s.y" r="18" :fill="'url(#'+id+'aura)'"/>
        <circle v-if="selected(s.name)&&active" :cx="mirror(s.x)" :cy="s.y" class="pulse" r="7" fill="none" :stroke="optimal?'#B45309':'#0F766E'" stroke-width="2"/>
        <circle :cx="mirror(s.x)" :cy="s.y" r="10" fill="transparent"/>
        <circle :cx="mirror(s.x)" :cy="s.y" r="6" fill="white" :stroke="selected(s.name)?'var(--teal)':'#6d8ba6'" stroke-width="2"/>
        <circle v-if="selected(s.name)" :cx="mirror(s.x)" :cy="s.y" r="3.4" fill="var(--teal)"/>
        <text :x="mirror(s.tx)" :y="s.ty" :text-anchor="left?'end':'start'" :fill="selected(s.name)?'var(--teal)':'var(--muted)'" font-size="13" font-weight="600">{{s.name}}</text>
      </g>
    </svg>
    <div v-if="mi" class="readings">
      <div>目标肌群<b>前臂伸肌群</b></div>
      <div>{{active?'实时输出':cmd?'上次指令':'反馈通道'}}<b :class="{ok:active}">{{cmd?cmd.current_ma+' mA · '+cmd.frequency_hz+' Hz · '+cmd.pulse_width_us+' µs':'CH '+data.mi_fes.fes_channel+' · 待机'}}</b></div>
    </div>
    <div v-else class="readings"><div>穴位组合<b>已选 {{points.length}} 穴</b></div><div>位置示意 · 虚线为掌侧投影<b class="ok">{{live?optimal?'守气维持':active?'穴位刺激中':'处方锁定':'点击穴位调整处方'}}</b></div></div>
  </section>
</template>
<style scoped>
.selectable {cursor:pointer}
.selectable:hover text {fill:var(--primary);text-decoration:underline}
.pulse {transform-origin:center;transform-box:fill-box;animation:resonate 1.2s ease-out infinite}
.delay {animation-delay:.45s}
@keyframes resonate {from{transform:scale(.8);opacity:.9}to{transform:scale(2);opacity:0}}
</style>
