<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Activity, ZoomIn, ZoomOut } from 'lucide-vue-next'
import type { Snapshot, Mode } from '../types/protocol'
import { connected } from '../services/consoleStore'
import { grid, useTrace } from '../services/canvas'
import defaults from '../../../configs/default_system.json'

const props=defineProps<{data:Snapshot,mode:Mode,matches:boolean}>()
const mi=computed(()=>props.mode==='mi_fes')
const active=computed(()=>connected.value && props.matches && props.data.engine.running && !props.data.engine.paused && props.data.hardware.output_active)
const names:Record<string,string>={biphasic_fes:'连续波',continuous_low_2hz:'低频连续波',continuous_high_100hz:'高频连续波',dense_disperse_2_100hz:'疏密波',intermittent:'断续波'}
const last=computed(()=>mi.value && props.matches?props.data.mi_fes.last_command:null)
// TEAS snapshots expose the setpoint and waveform, but omit timing fields.
const command=computed(()=>{
  if(last.value)return last.value
  const config=mi.value?defaults.mi:defaults.teas
  const teas=props.matches?props.data.teas_deqi:defaults.teas
  return {
    current_ma:mi.value?defaults.mi.current_ma:teas.current_ma,
    waveform:mi.value?'biphasic_fes':teas.waveform,
    frequency_hz:mi.value?defaults.mi.frequency_hz:teas.waveform.includes('100hz')?100:2,
    pulse_width_us:config.pulse_width_us,duration_s:config.duration_s,
    ramp_up_s:config.ramp_s,ramp_down_s:config.ramp_s
  }
})
const charge=computed(()=>command.value.current_ma*command.value.pulse_width_us/1000)
const ceiling=computed(()=>props.data.safety_limits[props.mode].max_charge_uc)
const ratio=computed(()=>charge.value/ceiling.value)
const zoom=ref(false)
let onset=0,received=0
const {canvas,render}=useTrace((ctx,w,h,now)=>{
  const c=command.value,rate=c.frequency_hz,duration=c.duration_s
  const plot=h-22, mid=plot/2+3, amplitude=plot*.35
  const width=w-6, phase=width*c.pulse_width_us/1e6/duration
  const age=Math.min(duration,props.data.engine.elapsed_s-onset+Math.min(.2,(now-received)/1000))
  grid(ctx,w,plot,20,8,5)
  ctx.translate(3,0)
  if(zoom.value){
    // Four phase widths at nominal amplitude, with equal positive and negative areas.
    ctx.beginPath()
    for(const [i,level] of [[0,0],[1,0],[1,1],[2,1],[2,-1],[3,-1],[3,0],[4,0]]){
      ctx.lineTo(i*width/4,mid-amplitude*level)
    }
    ctx.strokeStyle='#0F766E';ctx.lineWidth=2;ctx.stroke()
    ctx.fillStyle='#52677d';ctx.font='11px "PingFang SC",sans-serif';ctx.textAlign='center'
    ctx.fillText('+'+c.current_ma+' mA',width/8,mid-amplitude+4)
    ctx.fillText('−'+c.current_ma+' mA',width*7/8,mid+amplitude+4)
    ctx.fillText('0',width/4,h-5)
    ctx.fillText(c.pulse_width_us+' µs',width/2,h-5)
    ctx.fillText(2*c.pulse_width_us+' µs',width*3/4,h-5)
    return false
  }
  ctx.beginPath()
  ctx.moveTo(0,mid)
  // Use the same pulse indices as SyntheticEEG.stimulate.
  for(let i=0;i<Math.ceil(duration*rate);i++){
    if(c.waveform==='dense_disperse_2_100hz' && i%rate!==0 && i%rate<rate/2)continue
    if(c.waveform==='intermittent' && i%rate!==0)continue
    const t=i/rate,x=width*t/duration
    // A timing tick remains visible even at zero gain on the first ramp sample.
    ctx.fillStyle='#6d98b8'
    ctx.fillRect(x,2,1.4,4)
    const a=amplitude*Math.min(1,t/c.ramp_up_s,(duration-t)/c.ramp_down_s)
    ctx.lineTo(x,mid);ctx.lineTo(x,mid-a);ctx.lineTo(x+phase,mid-a)
    ctx.lineTo(x+phase,mid+a);ctx.lineTo(x+phase*2,mid+a);ctx.lineTo(x+phase*2,mid)
  }
  ctx.lineTo(width,mid)
  ctx.strokeStyle=active.value?'#0F766E':'#0F4C81'
  ctx.lineWidth=1.45
  ctx.stroke()
  ctx.strokeStyle='#86a5be';ctx.setLineDash([3,3]);ctx.lineWidth=1
  for(const sign of [-1,1]){
    const y=mid+sign*amplitude
    ctx.beginPath();ctx.moveTo(0,mid);ctx.lineTo(width*c.ramp_up_s/duration,y)
    ctx.lineTo(width*(1-c.ramp_down_s/duration),y);ctx.lineTo(width,mid);ctx.stroke()
  }
  ctx.setLineDash([])
  if(c.waveform==='intermittent'){
    // The default one-second train contains just the onset pulse, at zero ramp gain.
    ctx.fillStyle='#52677d';ctx.font='12px "PingFang SC",sans-serif';ctx.textAlign='center'
    ctx.fillText('脉冲间歇',width/2,mid-8)
  }
  ctx.fillStyle='#52677d';ctx.font='11px "PingFang SC", sans-serif'
  for(let k=0;k<=4;k++){
    ctx.textAlign=k===0?'left':k===4?'right':'center'
    ctx.fillText(+(duration*k*250).toFixed(1)+(k===4?' ms':''),width*k/4,h-5)
  }
  if(active.value){
    const x=age/duration*width
    const trail=ctx.createLinearGradient(x-35,0,x,0)
    trail.addColorStop(0,'#0F766E00');trail.addColorStop(1,'#0F766E25')
    ctx.fillStyle=trail;ctx.fillRect(x-35,0,35,plot)
    ctx.fillStyle='#0F766E';ctx.fillRect(x,0,1.5,plot)
  }
  return active.value && age<duration && now-received<200
})
watch(zoom,render)
watch(()=>props.mode,()=>{zoom.value=false})
watch(()=>[props.data.revision,props.mode,active.value] as const,([,,running],old)=>{
  if(running && !old?.[2])onset=Math.max(0,props.data.engine.elapsed_s-defaults.eeg.chunk_samples/props.data.hardware.sample_rate)
  received=performance.now()
  render()
},{immediate:true})
</script>
<template>
  <section class="panel studio-card">
    <div class="row"><Activity/><h2>双相刺激波形</h2>
      <span class="badge push dot" :class="{good:active}">{{!connected?'离线':active?'输出中':'待机'}}</span>
    </div>
    <div class="wave-body">
      <div class="row"><b>{{zoom?'单脉冲放大':names[command.waveform]}}</b><small class="push">{{last?active?'当前指令':'最近指令':mi?'默认预览':'默认时序 · 估算'}}</small></div>
      <canvas ref="canvas" :aria-label="zoom?'单脉冲双相波形':'双相对称脉冲列与线性渐变包络'"/>
      <div class="row pulse-detail">
        <button :title="zoom?'返回脉冲列':'放大单脉冲'" :aria-pressed="zoom" @click="zoom=!zoom">
          <ZoomOut v-if="zoom"/><ZoomIn v-else/>
          <svg viewBox="0 0 80 36" aria-hidden="true">
          <path d="M0 18H80" stroke="#afc1cf" stroke-dasharray="3 2"/>
          <path d="M0 18H20V3H40V33H60V18H80" fill="none" stroke="var(--teal)" stroke-width="2"/>
          </svg>
        </button>
        <b>{{command.current_ma}} mA</b><b>{{command.waveform==='dense_disperse_2_100hz'?'2/100':command.frequency_hz}} Hz</b><b>{{command.pulse_width_us}} µs</b>
      </div>
    </div>
    <div class="charge" :class="{excess:ratio>=1}">
      <div class="row">单相电荷 <b class="push">{{!mi?'≈ ':''}}{{charge.toFixed(2)}} / {{ceiling}} µC</b></div>
      <div class="track"><i :style="{width:Math.min(1,ratio)*100+'%'}"/></div>
    </div>
  </section>
</template>
<style scoped>
.wave-body {flex:1;display:grid;grid-template-rows:auto minmax(112px,1fr) auto;gap:10px;color:var(--ink-secondary);font-size:13px;padding-block:5px}
canvas {contain:size;min-width:0;width:100%;height:100%;min-height:0;border-radius:5px;background:#f9fbfd}
.pulse-detail {justify-content:space-between;color:var(--primary);gap:4px}
.pulse-detail button {padding:4px 6px;gap:4px;color:var(--teal);border-color:var(--line);background:var(--rail)}
.pulse-detail button:hover {background:var(--teal-soft)}
.pulse-detail svg:not(.lucide) {width:40px}
.pulse-detail .lucide {width:15px;height:15px}
.charge {font-size:13px;color:var(--muted);display:grid;align-content:center;gap:9px}
.charge b {color:var(--teal)}
.excess b {color:var(--danger)}
.excess i {background:var(--danger)}
</style>
