<script setup lang="ts">
import { onActivated, onDeactivated, onMounted, onUnmounted, ref, watch } from 'vue'
import type { Snapshot } from '../types/protocol'
const props = defineProps<{data:Snapshot}>()
const canvas = ref<HTMLCanvasElement>()
let frameId = 0
let start = 0
let lag = 0
let observer:ResizeObserver
function draw(now:number) {
  const el = canvas.value
  const ctx = el?.getContext('2d')
  if (!el || !ctx || !el.clientWidth) return
  const w=el.clientWidth, h=el.clientHeight, scale=window.devicePixelRatio || 1
  if(el.width!==Math.round(w*scale)||el.height!==Math.round(h*scale)){
    el.width=Math.round(w*scale)
    el.height=Math.round(h*scale)
  }
  ctx.setTransform(scale,0,0,scale,0,0)
  ctx.clearRect(0,0,w,h)
  const f=props.data.eeg_frame, row=h/f.channels.length
  const remaining=Math.max(0,lag-(now-start)/1000)
  const end=(f.timestamps.at(-1)??0)-remaining
  f.samples_uv.forEach((samples,ch)=>{
    const mid=(ch+.5)*row
    ctx.strokeStyle='#dbe3ec'
    ctx.lineWidth=1
    ctx.beginPath()
    ctx.moveTo(0,mid); ctx.lineTo(w,mid); ctx.stroke()
    ctx.strokeStyle=props.data.hardware.bad_channels.includes(f.channels[ch])?'#B91C1C':ch%2?'#0F766E':'#0F4C81'
    ctx.lineWidth=1.4
    ctx.beginPath()
    samples.forEach((uv,i)=>{
      const x=w*(1+(f.timestamps[i]-end)/2)
      const y=mid-Math.max(-50,Math.min(50,uv))*row/108
      if(i) ctx.lineTo(x,y)
      else ctx.moveTo(x,y)
    })
    ctx.stroke()
  })
  if(remaining>0) frameId=requestAnimationFrame(draw)
}
function render() {
  cancelAnimationFrame(frameId)
  frameId=requestAnimationFrame(draw)
}
watch(()=>props.data.engine.sample_index,(sample,previous)=>{
  const e=props.data.engine
  lag=e.running&&!e.paused?Math.max(0,Math.min(.2,(sample-previous)/props.data.hardware.sample_rate)):0
  start=performance.now()
  render()
})
onMounted(()=>{observer=new ResizeObserver(render); observer.observe(canvas.value!)})
onActivated(render)
onDeactivated(()=>cancelAnimationFrame(frameId))
onUnmounted(()=>{observer.disconnect(); cancelAnimationFrame(frameId)})
</script>
<template>
  <div class="scope">
    <div class="channels"><div v-for="ch in data.eeg_frame.channels">
      <b>{{ch}}</b><small class="badge" :class="data.hardware.bad_channels.includes(ch)?'alert':data.engine.sample_index?'good':''">
        {{data.hardware.bad_channels.includes(ch)?'异常':data.engine.sample_index?'正常':'待机'}}
      </small>
    </div></div>
    <canvas ref="canvas" aria-label="最近两秒原始脑电波形"/>
  </div>
  <div class="axis"><span v-for="s in ['−2 s','−1.5 s','−1 s','−0.5 s','0 s']">{{s}}</span></div>
</template>
