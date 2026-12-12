import { onActivated, onDeactivated, onMounted, onUnmounted, ref } from 'vue'

// Draw in CSS pixels. The callback requests another frame only during a sweep.
export function useTrace(draw:(ctx:CanvasRenderingContext2D,w:number,h:number,now:number)=>boolean) {
  const canvas=ref<HTMLCanvasElement>()
  const motion=matchMedia('(prefers-reduced-motion: reduce)')
  let frame=0, visible=true
  const size=new ResizeObserver(render)
  function paint(now:number){
    const el=canvas.value,ctx=el?.getContext('2d')
    if(!visible||!ctx||!el?.clientWidth||!el.clientHeight)return
    const w=el.clientWidth,h=el.clientHeight,dpr=window.devicePixelRatio||1
    if(el.width!==Math.round(w*dpr)||el.height!==Math.round(h*dpr)){
      el.width=Math.round(w*dpr)
      el.height=Math.round(h*dpr)
    }
    ctx.setTransform(dpr,0,0,dpr,0,0)
    ctx.clearRect(0,0,w,h)
    if(draw(ctx,w,h,motion.matches?Infinity:now))frame=requestAnimationFrame(paint)
  }
  function render(){
    cancelAnimationFrame(frame)
    if(visible)frame=requestAnimationFrame(paint)
  }
  function stop(){visible=false;cancelAnimationFrame(frame)}
  onMounted(()=>{size.observe(canvas.value!);motion.addEventListener('change',render)})
  onActivated(()=>{visible=true;render()})
  onDeactivated(stop)
  onUnmounted(()=>{stop();size.disconnect();motion.removeEventListener('change',render)})
  return {canvas,render}
}

export function grid(ctx:CanvasRenderingContext2D,w:number,h:number,cols:number,rows:number,major:number){
  ctx.lineWidth=1
  for(let i=0;i<=cols;i++){
    ctx.fillStyle=i%major?'#edf2f7':'#d8e4ee'
    ctx.fillRect(Math.round(w*i/cols),0,1,h)
  }
  for(let i=0;i<rows;i++){
    ctx.fillStyle='#e5edf4'
    ctx.fillRect(0,Math.round(h*i/rows),w,1)
  }
}
