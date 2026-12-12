<script setup lang="ts">
import { computed, ref, shallowRef, watch } from 'vue'
import { AudioWaveform, Pause, Play } from 'lucide-vue-next'
import type { Snapshot } from '../types/protocol'
import { dominantBand, rms } from '../services/signal'
import { grid, useTrace } from '../services/canvas'
const props=defineProps<{data:Snapshot}>()
const scale=ref(50)
const frozen=shallowRef<Snapshot>()
const source=computed(()=>frozen.value??props.data)
const frame=computed(()=>source.value.eeg_frame)
const stats=computed(()=>frame.value.channels.map((name,i)=>{
  const xs=frame.value.samples_uv[i]
  return {name,rms:rms(xs),band:dominantBand(xs,frame.value.sample_rate),bad:source.value.hardware.bad_channels.includes(name)}
}))
let start=0,lag=0
const {canvas,render}=useTrace((ctx,w,h,now)=>{
  const f=frame.value,row=h/f.channels.length
  const remaining=Math.max(0,lag-(now-start)/1000)
  const end=(f.timestamps.at(-1)??0)-remaining
  grid(ctx,w,h,20,f.channels.length,5)
  f.samples_uv.forEach((samples,ch)=>{
    const mid=(ch+.5)*row
    ctx.fillStyle='#ccdce8'
    ctx.fillRect(0,Math.round(mid),w,1)
    ctx.strokeStyle=stats.value[ch].bad?'#B91C1C':ch%2?'#0F766E':'#0F4C81'
    ctx.lineWidth=1.35
    ctx.beginPath()
    samples.forEach((uv,i)=>{
      const x=w*(1+(f.timestamps[i]-end)/2)
      const y=mid-Math.max(-1,Math.min(1,uv/scale.value))*row*.46
      if(i)ctx.lineTo(x,y)
      else ctx.moveTo(x,y)
    })
    ctx.stroke()
  })
  return remaining>0
})
watch(()=>[props.data.instance_id,props.data.engine.session_id].join('/'),()=>{frozen.value=undefined})
watch(source,(next,old)=>{
  const e=next.engine
  lag=!frozen.value&&e.running&&!e.paused&&e.session_id===old.engine.session_id
    ? Math.max(0,Math.min(.2,(e.sample_index-old.engine.sample_index)/next.hardware.sample_rate)):0
  start=performance.now()
  render()
})
watch(scale,render)
function toggle(){
  frozen.value=frozen.value?undefined:props.data
  lag=0
  render()
}
</script>
<template>
  <section class="panel stack">
    <div class="row tools">
      <AudioWaveform/><h2>原始脑电</h2>
      <div class="segmented push" role="group" aria-label="幅值范围">
        <button v-for="n in [50,100,200]" :class="{chosen:scale===n}" :aria-pressed="scale===n" @click="scale=n">±{{n}} µV</button>
      </div>
      <button class="freeze" :disabled="!frame.timestamps.length" :class="{held:frozen}" :aria-pressed="!!frozen" @click="toggle">
        <Play v-if="frozen"/><Pause v-else/>{{frozen?'恢复显示':'冻结波形'}}
      </button>
    </div>
    <div class="monitor">
      <small>通道</small><small>{{frozen?'已冻结 · '+frozen.engine.elapsed_s.toFixed(2)+' s':'最近 2 s'}} · ±{{scale}} µV</small><small>RMS (µV)</small><small>主频带</small>
      <canvas ref="canvas" :style="{gridRow:'2 / span '+stats.length}" aria-label="最近两秒脑电，各通道中心线为零"/>
      <template v-for="s in stats" :key="s.name">
        <b class="channel" :class="{red:s.bad}">{{s.name}}{{s.bad?' !':''}}<small>±{{scale}}</small></b>
        <b :class="{red:s.bad}">{{s.rms?.toFixed(2)??'—'}}</b>
        <b class="ok">{{s.band}}</b>
      </template>
      <div class="axis"><span v-for="s in ['−2 s','−1.5 s','−1 s','−0.5 s','0 s']">{{s}}</span></div>
    </div>
    <small>显示帧 {{frame.sample_rate}} Hz · 主频带按显示帧估算，θ 4–8、α 8–13、β 13–30 Hz</small>
  </section>
</template>
<style scoped>
.tools {flex-wrap:wrap}
.tools button {font-size:12px;padding:6px 9px}
.held {background:var(--amber-soft);color:var(--amber);border-color:#f1cca3}
.monitor {display:grid;grid-template-columns:48px minmax(0,1fr) 74px 50px;align-items:center;text-align:center;font-size:13px}
.monitor>small {padding-bottom:6px}
.monitor>small:nth-child(-n+2),.channel {text-align:left}
.channel {grid-column:1;display:grid;align-content:center;height:clamp(42px,5.7vh,64px)}
.channel small {font-size:11px}
canvas {grid-column:2;width:100%;height:100%;min-height:0;background:#fbfdff;align-self:stretch;contain:size}
.axis {grid-column:2;color:var(--muted);font-size:11px;margin-top:5px}
@media(max-width:650px){.monitor {grid-template-columns:36px minmax(0,1fr) 58px 38px}.axis {gap:0}.axis span:nth-child(even){display:none}}
</style>
