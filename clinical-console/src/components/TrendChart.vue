<script setup lang="ts">
import { computed, ref, useId } from 'vue'
import { ChartSpline } from 'lucide-vue-next'
import { trend } from '../services/consoleStore'
import type { Mode, Snapshot } from '../types/protocol'
const props=defineProps<{mode:Mode,data:Snapshot,matches:boolean}>()
const id=useId()
const mi=computed(()=>props.mode==='mi_fes')
const end=computed(()=>Math.max(60,props.matches?props.data.engine.elapsed_s:0))
const max=computed(()=>mi.value?1:props.data.safety_limits.teas_deqi.max_current_ma)
const points=computed(()=>props.matches?trend.value.map(p=>({...p,x:(p.t-end.value+60)*10})):[])
const hover=ref<number>()
function inspect(event:PointerEvent){
  const rect=(event.currentTarget as HTMLElement).getBoundingClientRect()
  hover.value=(event.clientX-rect.left)/rect.width*600
}
const focus=computed(()=>{
  const list=points.value
  if(!list.length||hover.value===undefined)return list.at(-1)
  const x=hover.value
  return list.reduce((a,b)=>Math.abs(b.x-x)<Math.abs(a.x-x)?b:a)
})
const line=computed(()=>points.value.flatMap(p=>p.value===null?[]:[[p.x,100-p.value*100]]))
const secondary=computed(()=>points.value.map(p=>[p.x,100-p.second/max.value*100]))
</script>
<template>
  <section class="panel chart">
    <div class="row">
      <ChartSpline/><h2>实时趋势</h2>
      <small class="legend push">{{mi?'意图置信度':'得气 D(t)'}}</small>
      <small class="legend alt">{{mi?'触发阈值':'设定电流 (mA)'}}</small>
    </div>
    <div class="row caption">
      <small>60 s 窗口</small>
      <span class="badge push" v-if="focus">{{hover===undefined?'最新':'采样'}} {{focus.t.toFixed(1)}} s · {{focus.value?.toFixed(2)??'—'}} / {{focus.second.toFixed(2)}}{{mi?'':' mA'}}</span>
    </div>
    <div class="plot" @pointermove="inspect" @pointerleave="hover=undefined">
      <div v-for="i in [1,.75,.5,.25,0]" class="gridline" :style="{top:100-i*100+'%'}">
        <span>{{i.toFixed(2)}}</span><span v-if="!mi">{{+(i*max).toFixed(2)}}</span>
      </div>
      <svg viewBox="0 0 600 100" preserveAspectRatio="none" role="img" aria-label="最近六十秒训练趋势">
        <defs><linearGradient :id="id" x2="0" y2="1"><stop stop-color="#0F4C81" stop-opacity=".16"/><stop offset="1" stop-color="#0F4C81" stop-opacity=".01"/></linearGradient></defs>
        <path v-for="x in [0,150,300,450,600]" :d="'M'+x+' 0v100'" stroke="var(--line)"/>
        <polygon v-if="line.length" :points="line.join(' ')+' '+line.at(-1)![0]+',100 '+line[0][0]+',100'" :fill="'url(#'+id+')'"/>
        <path v-if="mi" :d="'M0 '+(100-data.mi_fes.threshold*100)+'H600'" stroke="var(--amber)" stroke-dasharray="6 4" stroke-width="1.6"/>
        <template v-else>
          <path d="M0 35H600M0 65H600" stroke="var(--teal)" stroke-opacity=".55" stroke-dasharray="3 4"/>
          <polyline :points="secondary.join(' ')" stroke="var(--amber)" stroke-dasharray="6 4"/>
        </template>
        <polyline :points="line.join(' ')" stroke="var(--primary)"/>
      </svg>
      <div v-if="focus" class="cursor" :class="{hovering:hover!==undefined}" :style="{left:focus.x/6+'%'}">
        <i v-if="focus.value!==null" :style="{top:100-focus.value*100+'%'}"/>
        <i class="second" :style="{top:100-focus.second/max*100+'%'}"/>
      </div>
      <div v-else class="placeholder">等待训练数据</div>
      <div class="ticks"><span v-for="i in [60,45,30,15,0]">{{Math.floor(end-i)}}s</span></div>
    </div>
  </section>
</template>
<style scoped>
.caption {height:26px;margin-top:8px}
.plot {position:relative;margin:18px 46px 28px 42px;height:118px;font-size:11px;color:var(--muted);cursor:crosshair}
.gridline {position:absolute;width:100%;border-top:1px dashed var(--line)}
.gridline span {position:absolute;right:calc(100% + 8px);transform:translateY(-50%);white-space:nowrap;text-align:right}
.gridline span:nth-child(2) {right:auto;left:calc(100% + 8px);text-align:left;color:var(--amber)}
.plot svg {position:absolute;inset:0;width:100%;height:100%;overflow:visible}
polyline,path {fill:none;vector-effect:non-scaling-stroke;stroke-linejoin:round}
polyline {stroke-width:2px}
.ticks {position:absolute;top:calc(100% + 10px);width:100%}
.placeholder {position:absolute;width:100%;top:55%;text-align:center;font-size:13px}
.cursor {position:absolute;height:100%;pointer-events:none}
.hovering {border-left:1px dashed var(--muted)}
.cursor i {position:absolute;transform:translate(-50%,-50%);width:10px;height:10px;border:2px solid white;background:var(--primary);border-radius:50%}
.cursor .second {background:var(--amber)}
</style>
