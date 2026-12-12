export function rms(samples:number[] = []) {
  if (!samples.length) return null
  return Math.sqrt(samples.reduce((sum,x)=>sum+x*x,0)/samples.length)
}

// Dominant display-frame band, not the decoder's full-rate spectral features.
export function dominantBand(samples:number[], rate:number) {
  if(samples.length<rate || !samples.some(x=>x!==0)) return '—'
  const n=samples.length
  const mean=samples.reduce((sum,x)=>sum+x,0)/n
  const windowed=samples.map((x,i)=>(x-mean)*(.5-.5*Math.cos(2*Math.PI*i/(n-1))))
  const power=[0,0,0]
  for(let k=Math.ceil(4*n/rate); k<=Math.min(30,rate/2)*n/rate;k++){
    const hz=k*rate/n, angle=2*Math.PI*k/n
    let re=0, im=0
    windowed.forEach((x,i)=>{re+=x*Math.cos(i*angle); im-=x*Math.sin(i*angle)})
    power[hz<8?0:hz<13?1:2]+=re*re+im*im
  }
  return Math.max(...power)>0?['θ','α','β'][power.indexOf(Math.max(...power))]:'—'
}
