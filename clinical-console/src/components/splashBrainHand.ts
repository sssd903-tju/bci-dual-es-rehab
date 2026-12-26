import { freezeSurface, readLogo, smooth, stamp, surface, type Context, type Painter } from "./splashCanvas";

// Follow the pulse, then the two hemispheres of the 512 px SVG.
const spine = [
  [88,255], [107,255], [126,255], [145,255], [164,255], [179,225],
  [194,196], [206,220], [225,257], [237,280], [251,245], [267,203],
  [286,155], [297,182], [309,211], [320,238], [348,238], [378,238],
  [408,238], [439,238], [445,210], [441,179], [415,147], [407,110],
  [384,86], [348,75], [326,50], [295,45], [267,56], [256,87],
  [244,56], [218,45], [184,50], [164,75], [125,86], [103,111],
  [97,147], [72,182], [69,219], [88,255],
];
const ocean = "#0284C7", blue = "#0EA5E9", sky = "#38BDF8", ice = "#F0FDFF";
const jade = "#0D9488", teal = "#14B8A6", mint = "#14D6B0", aqua = "#99FFF4";
export const orbitEnd = 1.92;
const art = 512, waveBottom = 300;
const distance = [0];
for (let i = 1; i < spine.length; i++) {
  const [x, y] = spine[i], [ax, ay] = spine[i - 1];
  distance.push(distance[i - 1] + Math.hypot(x - ax, y - ay));
}
const length = distance[distance.length - 1], waveEnd = distance[19];

function headAt(t: number) {
  return length * (1 - (1 - Math.min(t, .76) / .76) ** 4);
}

function splitLogo(logo: HTMLImageElement) {
  const blueMark = readLogo(logo), { width, height, data } = blueMark;
  const hand = surface(width, height);
  const palmMark = hand.createImageData(width, height);
  palmMark.data.set(data);
  // Keep all source RGB and assign each coverage byte exactly once.
  for (let k = 0; k < data.length; k += 4) {
    if (data[k + 2] > data[k + 1]) palmMark.data[k + 3] = 0;
    else data[k + 3] = 0;
  }
  return { blueMark, palmMark, hand };
}

// Bake arc length and transverse distance for the flowing ink.
function measureStroke(indices: number[]) {
  const along = new Float32Array(indices.length), across = new Float32Array(indices.length);
  const arrival = new Float32Array(indices.length);
  const segments = spine.slice(1).map(([x, y], i) => {
    const [ax, ay] = spine[i], dx = x - ax, dy = y - ay;
    const start = distance[i], size = Math.hypot(dx, dy);
    return { ax, ay, tx: dx / size, ty: dy / size, size, start,
      left: Math.min(ax, x) - 80, right: Math.max(ax, x) + 80,
      top: Math.min(ay, y) - 80, bottom: Math.max(ay, y) + 80 };
  });
  // Bin segments by the support of the 80 px blending kernel.
  const tile = 32, columns = art / tile;
  const tiles = Array.from({ length: columns * Math.ceil(waveBottom / tile) }, (_, i) => {
    const x = i % columns * tile, y = Math.floor(i / columns) * tile;
    return segments.filter(s => x < s.right && x + tile > s.left && y < s.bottom && y + tile > s.top);
  });
  for (let i = 0; i < indices.length; i++) {
    const p = indices[i] / 4, x = p % art + .5, y = Math.floor(p / art) + .5;
    let best = Infinity, time = 0, weight = 0;
    for (const s of tiles[Math.floor(y / tile) * columns + Math.floor(x / tile)]) {
      const dx = x - s.ax, dy = y - s.ay;
      const proj = dx * s.tx + dy * s.ty;
      const u = Math.max(0, Math.min(s.size, proj));
      const d2 = (dx - u * s.tx) ** 2 + (dy - u * s.ty) ** 2;
      // Blend adjacent tangent projections at the inside of the pulse.
      const falloff = Math.max(0, 1 - d2 / 6400);
      const w = s.size * falloff * falloff * falloff;
      weight += w;
      time += w * (s.start + proj);
      if (d2 < best) {
        best = d2;
        along[i] = s.start + u;
        across[i] = (dx * s.ty > dy * s.tx ? -1 : 1) * Math.sqrt(d2);
      }
    }
    arrival[i] = (weight ? time / weight : along[i]) + best / 36;
  }
  return { along, across, arrival };
}

function createStroke(logo: HTMLImageElement) {
  const { blueMark, palmMark, hand } = splitLogo(logo);
  const blue = blueMark.data;
  const indices: number[] = [];
  // Navy and teal are separate layers even where the fingertips rise above the pulse.
  for (let k = 0; k < blue.length; k += 4) {
    if (blue[k + 3]) indices.push(k);
  }
  hand.putImageData(palmMark, 0, 0);
  const wave = surface(art, waveBottom);
  wave.putImageData(blueMark, 0, 0);
  const { along, across, arrival } = measureStroke(indices);
  const layer = surface(art, waveBottom), frame = layer.createImageData(art, waveBottom);
  const source = new Uint32Array(blue.buffer), pixels = new Uint32Array(frame.data.buffer);
  function write(t: number) {
    const head = headAt(t);
    // Let the fine EEG taper merge into the broad ink at the shoulder.
    // Only the curved, feathered front continues around the brain.
    const taper = Math.min(waveEnd, head - 122 * smooth(.02, .12, t));
    const ink = head - 122 + 150 * smooth(.30, .76, t);
    const out = frame.data;
    pixels.fill(0);
    for (let i = 0; i < indices.length; i++) {
      const k = indices[i], phase = ink - arrival[i];
      if (phase >= 12) {
        pixels[k / 4] = source[k / 4];
        continue;
      }
      // Only the feather and the thin EEG stroke need shading.
      const d = across[i], inside = d > -9 && d < 9 && along[i] < taper;
      if (phase <= -12 && !inside) continue;
      const fill = smooth(-12, 12, phase);
      let stroke = 0, edge = 0;
      if (inside) {
        const lag = taper - along[i], radius = 8 * smooth(0, 62, lag);
        stroke = smooth(0, 8, lag) * (1 - smooth(radius - 1, radius + 1, Math.abs(d)));
        edge = (1 - fill) * (1 - smooth(.5, 2, Math.abs(d + radius - 1.5)));
      }
      // Interpolate the #0067AC core and #38BDF8 edge back to the original ink.
      out[k] = blue[k] * fill + 56 * edge;
      out[k + 1] = 103 + (blue[k + 1] - 103) * fill + 86 * edge;
      out[k + 2] = 172 + (blue[k + 2] - 172) * fill + 76 * edge;
      out[k + 3] = blue[k + 3] * Math.max(fill, stroke);
    }
    layer.putImageData(frame, 0, 0);
  }
  return { hand: freezeSurface(hand), wave: freezeSurface(wave), layer, write };
}

// Smooth endpoints and a unit peak at sin(πu)² exp(-u)'s stationary point.
function catchLift(t: number) {
  const u = Math.max(0, Math.min(1, (t - .88) / .42));
  const peak = Math.atan(2 * Math.PI) / Math.PI;
  return -3.2 * Math.exp(peak - u) * (Math.sin(Math.PI * u) / Math.sin(Math.PI * peak)) ** 2;
}

function liftRemaining(t: number) {
  return Math.max(0, Math.min(1, (1.18 - t) / .88)) ** 3.6;
}

function createMark(logo: HTMLImageElement) {
  const stroke = createStroke(logo);
  const work = surface(art, art + 100);
  return (ctx: Context, t: number, side: number) => {
    if (t <= 0) return;
    if (t >= 1.66) return stamp(ctx, logo, side, 1);
    const scale = art / side;
    work.clearRect(0, 0, art, work.canvas.height);
    if (t >= 1.30) {
      work.drawImage(logo, 0, 0);
    } else {
      if (t < .76) stroke.write(t);
      work.drawImage(t < .76 ? stroke.layer.canvas : stroke.wave, 0, catchLift(t) * scale);
      if (t > .30) {
        const r = liftRemaining(t);
        work.save();
        work.translate(256 - 7 * r * r * scale, 256 + 22 * r * scale);
        work.rotate(-4.2 * Math.PI / 180 * r);
        work.globalAlpha = smooth(.30, .49, t);
        work.drawImage(stroke.hand, -256, -256);
        work.restore();
      }
    }
    if (t > 1.06) {
      // Only change colour. source-atop preserves even subpixel edge coverage.
      const center = -.64 + 1.26 * (t - 1.06) / .60;
      const x = art * (.5 + .6 * center), y = art * (.5 - .8 * center);
      const r = .112 * art;
      const band = work.createLinearGradient(x - .6 * r, y + .8 * r, x + .6 * r, y - .8 * r);
      band.addColorStop(0, "#A1F5FF00");
      band.addColorStop(.39, "#A1F5FF42");
      band.addColorStop(.5, "#F5FFFFC2");
      band.addColorStop(.61, "#A1F5FF42");
      band.addColorStop(1, "#A1F5FF00");
      work.globalCompositeOperation = "source-atop";
      work.fillStyle = band;
      work.fillRect(0, 0, art, art);
      // A second, much narrower reflection trails on the same coverage mask.
      const offset = .066 * art, half = .011 * art;
      const line = work.createLinearGradient(x - .6 * (offset + half), y + .8 * (offset + half),
        x - .6 * (offset - half), y + .8 * (offset - half));
      line.addColorStop(0, "#99FFF400");
      line.addColorStop(.5, "#99FFF449");
      line.addColorStop(1, "#99FFF400");
      work.fillStyle = line;
      work.fillRect(0, 0, art, art);
      work.globalCompositeOperation = "source-over";
    }
    ctx.globalAlpha = 1;
    ctx.drawImage(work.canvas, -side / 2, -side / 2, side, work.canvas.height / scale);
  };
}

// Trace centres are in display pixels. A continuous outline on each pass
// keeps translucent tapers free of seams, even at the tightest bends.
type Section = { x: number; y: number; width: number };

function band(ctx: Context, path: Section[], scale: number, alpha: number, from: string, to = from) {
  const last = path.length - 1;
  if (last < 1 || alpha <= 0) return;
  if (from === to) ctx.fillStyle = from;
  else {
    const gradient = ctx.createLinearGradient(path[0].x, path[0].y, path[last].x, path[last].y);
    gradient.addColorStop(0, from);
    gradient.addColorStop(1, to);
    ctx.fillStyle = gradient;
  }
  ctx.globalAlpha = alpha;
  ctx.beginPath();
  for (const sign of [1, -1]) {
    for (let j = 0; j <= last; j++) {
      const i = sign === 1 ? j : last - j;
      const a = path[Math.max(0, i - 1)], b = path[Math.min(last, i + 1)];
      const dx = b.x - a.x, dy = b.y - a.y, p = path[i];
      const k = sign * .5 * p.width * scale / (Math.hypot(dx, dy) || 1);
      ctx.lineTo(p.x - k * dy, p.y + k * dx);
    }
  }
  ctx.fill();
}

// A cut diamond or a slender four-ray star. Keep the coloured silhouette
// visible around the bright centre on both white and the blue ink.
function glint(ctx: Context, x: number, y: number, size: number, alpha: number,
               body: string, core: string, star: boolean) {
  ctx.globalAlpha = alpha;
  function cut(radius: number, color: string) {
    const shoulder = radius * .21, w = star ? radius : .82 * radius;
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.moveTo(x, y - radius);
    if (star) ctx.lineTo(x + shoulder, y - shoulder);
    ctx.lineTo(x + w, y);
    if (star) ctx.lineTo(x + shoulder, y + shoulder);
    ctx.lineTo(x, y + radius);
    if (star) ctx.lineTo(x - shoulder, y + shoulder);
    ctx.lineTo(x - w, y);
    if (star) ctx.lineTo(x - shoulder, y - shoulder);
    ctx.fill();
  }
  cut(.5 * size, body);
  cut((star ? .29 : .22) * size, core);
}

// Knot, drift, diameter and onset as the ink reaches each turn.
const wake = [
  [7, -18, -39, 2.6, 0.040], [12, 8, -32, 1.7, 0.045], [15, -5, -50, 2.1, 0.075], [18, -24, -46, 1.5, 0.115],
  [20, 15, -56, 2.4, 0.140], [22, 32, -36, 1.8, 0.160], [25, 68, -19, 2.9, 0.185], [28, 38, -63, 1.7, 0.205],
  [29, 9, -75, 2.3, 0.225], [30, -22, -65, 1.5, 0.260], [31, 12, -85, 2.8, 0.310], [32, -15, -66, 1.8, 0.370],
  [33, 7, -73, 2.4, 0.450], [34, -24, -52, 1.6, 0.495], [36, -34, -38, 2.2, 0.590], [37, -24, -24, 1.5, 0.635],
].map(([k, dx, dy, size, start], i) => ({
  x: spine[k][0], y: spine[k][1], dx, dy, size, start,
  life: Math.min(.26 + .035 * (i % 4), .90 - start), color: i % 2 ? blue : ocean,
}));

const motes = [
  [322, 273, 9, -45, 1.8], [363, 247, 9, -54, 2.8], [399, 236, 19, -46, 1.5],
  [341, 255, 16, -38, 2.1], [384, 237, 10, -47, 1.7], [421, 250, 24, -54, 2.6],
  [312, 281, 17, -44, 1.4], [354, 249, 5, -36, 1.9], [410, 244, 25, -41, 1.6],
  [377, 241, 9, -52, 2.7], [336, 266, 15, -43, 1.7],
].map(([x, y, dx, dy, size], i) => ({ x, y, dx, dy, size, start: .90 + .04 * i, life: .42, color: jade }));

function glints(ctx: Context, t: number, side: number, rise: boolean) {
  const points = rise ? motes : wake, scale = side / art;
  for (let i = 0; i < points.length; i++) {
    const p = points[i], u = (t - p.start) / p.life;
    if (u <= 0 || u >= 1) continue;
    const travel = u * (2 - u), sway = rise ? (i % 2 ? 5 : -5) * Math.sin(2 * Math.PI * u) : 0;
    const x = (p.x - 256 + p.dx * travel + sway) * scale, y = (p.y - 256 + p.dy * travel) * scale;
    const star = rise && i % 4 === 1;
    const alpha = (rise ? .96 : .62) * Math.sin(Math.PI * u) * (star ? .75 + .25 * Math.cos(4 * Math.PI * u) : 1);
    // Interpolate jade to blue and #5EEAD4 to #7DD3FC as the motes rise.
    const cool = smooth(.18, .84, u);
    const body = rise ? `rgb(${13 + cool} ${148 + 17 * cool} ${136 + 97 * cool})` : p.color;
    const core = rise ? `rgb(${94 + 31 * cool} ${234 - 23 * cool} ${212 + 40 * cool})` : ice;
    glint(ctx, x, y, p.size, alpha, body, core, star);
  }
}

function cradle(ctx: Context, t: number, side: number, rim: boolean) {
  const u = rim ? smooth(.38, 1.04, t) : smooth(.86, 1.36, t);
  if (u <= 0 || u >= 1) return;
  ctx.save();
  if (rim) {
    const r = liftRemaining(t);
    ctx.translate(-7 * r * r, 22 * r);
    ctx.rotate(-4.2 * Math.PI / 180 * r);
  }
  const path: Section[] = [], scale = side / art, lift = catchLift(t);
  for (let i = 0; i <= 24; i++) {
    const f = i / 24, v = rim ? u - Math.min(u, .52) * (1 - f) : f;
    if (rim) {
      path.push({ x: (70 + 79 * v) * scale, y: (36 - v * (18 + v * (194 - 162 * v))) * scale,
        width: 2.4 * f });
    } else {
      const flash = 1 - smooth(0, .34, Math.abs(v - u));
      path.push({ x: (-81 + 183 * v) * scale, y: (18 + v * (47 - v * (60 + 44 * v))) * scale + .5 * lift,
        width: 4 * v * (1 - v) * (1.35 - .28 * lift + .85 * flash) });
    }
  }
  if (rim) {
    const alpha = smooth(.38, .55, t) * (1 - smooth(.86, 1.04, t));
    band(ctx, path, 1, alpha, jade, teal);
    band(ctx, path, .45, alpha, aqua);
    const tip = path[path.length - 1];
    glint(ctx, tip.x, tip.y, 2.8, alpha, jade, ice, false);
  } else {
    const alpha = .84 * 4 * u * (1 - u);
    band(ctx, path, 1, alpha, jade, blue);
    band(ctx, path, .63, alpha, mint, sky);
    band(ctx, path, .29, alpha, aqua, "#E0F9FF");
  }
  ctx.restore();
}

function orbits(ctx: Context, t: number, side: number) {
  const u = smooth(1, orbitEnd, t);
  if (u <= 0 || u >= 1) return;
  const radius = side * (.50 + .12 * u), fade = smooth(1, 1.28, t) * (1 - smooth(1.52, orbitEnd, t));
  ctx.globalAlpha = .11 * fade;
  ctx.strokeStyle = ocean;
  ctx.lineWidth = .65;
  ctx.beginPath();
  ctx.arc(0, 0, radius, 0, 2 * Math.PI);
  ctx.stroke();
  for (const lower of [false, true]) {
    const path: Section[] = [];
    for (let i = 0; i <= 48; i++) {
      const v = i / 48, angle = (155 + 32 * u + 112 * v + (lower ? 180 : 0)) * Math.PI / 180;
      path.push({ x: radius * Math.cos(angle), y: radius * Math.sin(angle), width: .4 + 2 * v ** 1.4 });
    }
    const body = lower ? jade : ocean, light = lower ? mint : sky, head = lower ? "#CCFFF7" : "#E0F9FF";
    band(ctx, path, 1, .88 * fade, body);
    band(ctx, path, .68, .96 * fade, body, light);
    band(ctx, path, .35, .95 * fade, light, head);
    const tip = path[path.length - 1];
    glint(ctx, tip.x, tip.y, 3.2, fade, body, head, true);
  }
}

export function createBrainHand(logo: HTMLImageElement): Painter {
  const mark = createMark(logo);
  return (ctx, t, side) => {
    orbits(ctx, t, side);
    cradle(ctx, t, side, false);
    if (t > .90 && t < 1.72) glints(ctx, t, side, true);
    mark(ctx, t, side);
    if (t > .04 && t < .90) glints(ctx, t, side, false);
    cradle(ctx, t, side, true);
    ctx.globalAlpha = 1;
  };
}
