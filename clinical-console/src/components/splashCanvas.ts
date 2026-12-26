export function smooth(from: number, to: number, value: number) {
  const p = Math.max(0, Math.min(1, (value - from) / (to - from)));
  return p * p * (3 - 2 * p);
}

export function surface(width: number, height: number) {
  if (typeof OffscreenCanvas !== "undefined") {
    const ctx = new OffscreenCanvas(width, height).getContext("2d");
    if (ctx) return ctx;
  }
  const layer = document.createElement("canvas");
  layer.width = width;
  layer.height = height;
  return layer.getContext("2d")!;
}

export function freezeSurface(ctx: ReturnType<typeof surface>) {
  return "transferToImageBitmap" in ctx.canvas ? ctx.canvas.transferToImageBitmap() : ctx.canvas;
}

export function readLogo(logo: HTMLImageElement) {
  const w = logo.naturalWidth, h = logo.naturalHeight;
  const source = surface(w, h);
  source.drawImage(logo, 0, 0);
  return source.getImageData(0, 0, w, h);
}

export type Context = CanvasRenderingContext2D;
export type Painter = (ctx: Context, time: number, side: number) => void;

export function stamp(ctx: Context, image: CanvasImageSource, size: number, alpha: number, x = 0, y = 0) {
  if (alpha <= 0) return;
  ctx.globalAlpha = alpha;
  ctx.drawImage(image, x - size / 2, y - size / 2, size, size);
}
