<script setup lang="ts">
import { computed, useId } from 'vue'
const props=defineProps<{value:number|null, label:string, marks:number[], percent?:boolean, color:string}>()
const id=useId()
const progress=computed(()=>Math.max(0, Math.min(props.value??0,1)))
const arcLength=84*1.5*Math.PI
// The open quadrant is centered at six o'clock.
function point(value:number,r:number){
  const angle=(135+270*value)*Math.PI/180
  return {x:110+Math.cos(angle)*r,y:108+Math.sin(angle)*r}
}
</script>
<template>
  <svg class="precision" viewBox="0 0 220 198" role="img" :aria-label="label+' '+(value===null?'待评估':percent?Math.round(value*100)+'%':value.toFixed(2))">
    <defs><linearGradient :id="id" x2="1" y2="1"><stop stop-color="#EAF2F9"/><stop offset="1" stop-color="#D6E5F2"/></linearGradient></defs>
    <g transform="rotate(135 110 108)" fill="none" stroke-width="14" stroke-linecap="round">
      <circle cx="110" cy="108" r="84" :stroke-dasharray="arcLength+' 530'" :stroke="'url(#'+id+')'"/>
      <circle v-if="progress" class="arc" cx="110" cy="108" r="84" :stroke-dasharray="progress*arcLength+' 530'" :stroke="color"/>
    </g>
    <path v-for="n in 61" :key="n" :d="(n-1)%5?'M205 108h4':'M204 108h8'" :stroke="(n-1)%5?'#bdcddc':'#7691aa'" :stroke-width="(n-1)%5?1:1.6" :transform="'rotate('+(135+4.5*(n-1))+' 110 108)'"/>
    <g v-for="m in marks" :key="m">
      <path d="M185 108h18" stroke="var(--amber)" stroke-width="3" :transform="'rotate('+(135+270*m)+' 110 108)'"/>
      <text :x="point(m,61).x" :y="point(m,61).y+4" fill="var(--amber)">{{percent?Math.round(m*100):m}}</text>
    </g>
    <circle :cx="point(progress,84).x" :cy="point(progress,84).y" r="6" fill="white" :stroke="color" stroke-width="4"/>
    <text x="110" y="121" :fill="color" font-size="41" font-weight="650">{{value===null?'—':percent?Math.round(value*100):value.toFixed(2)}}<tspan v-if="percent" font-size="19">%</tspan></text>
    <text x="110" y="145" font-size="14">{{label}}</text>
    <text x="51" y="193">{{percent?'0':'0.00'}}</text><text x="169" y="193">{{percent?'100':'1.00'}}</text>
  </svg>
</template>
<style scoped>
.precision {display:block;width:100%;max-height:199px;text-anchor:middle;fill:var(--muted);font-size:12px;font-weight:500}
.arc {transition:stroke-dasharray .2s ease-out,stroke .2s ease-out}
circle:last-of-type:not(.arc) {transition:cx .2s ease-out,cy .2s ease-out}
</style>
