import { onMounted, onUnmounted, watchEffect, type Ref } from 'vue';

export function scope(canvas: Ref<HTMLCanvasElement | undefined>, paint: (c: CanvasRenderingContext2D, w: number, h: number) => void) {
  let observer: ResizeObserver;
  function draw() {
    const el = canvas.value, ctx = el?.getContext('2d');
    if (!el || !ctx || !el.clientWidth || !el.clientHeight) return;
    const w = el.clientWidth, h = el.clientHeight, d = devicePixelRatio;
    if (el.width !== Math.round(w * d) || el.height !== Math.round(h * d)) {
      el.width = Math.round(w * d);
      el.height = Math.round(h * d);
    }
    ctx.setTransform(d, 0, 0, d, 0, 0);
    ctx.clearRect(0, 0, w, h);
    paint(ctx, w, h);
  }
  watchEffect(() => { if (canvas.value)
    draw(); }, { flush: 'post' });
  onMounted(() => { observer = new ResizeObserver(draw); observer.observe(canvas.value!); });
  onUnmounted(() => observer.disconnect());
}
