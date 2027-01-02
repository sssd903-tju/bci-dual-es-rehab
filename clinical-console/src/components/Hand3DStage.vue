<script setup lang="ts">
import { computed, onActivated, onDeactivated, onMounted, onUnmounted, ref, watch } from 'vue';
import {
  ACESFilmicToneMapping, CanvasTexture, Color, CylinderGeometry, DirectionalLight, Group, HemisphereLight,
  LatheGeometry, MathUtils, Mesh, MeshBasicMaterial, MeshStandardMaterial, PerspectiveCamera, PlaneGeometry,
  PMREMGenerator, Scene, SkinnedMesh, Spherical, SRGBColorSpace, Vector2, WebGLRenderer,
  type Object3D, type WebGLRenderTarget
} from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import { handView, poseAmount, rig } from '../services/handPoses';
import { affectedSide, gesture, gestures, preview, live, phaseName, online } from '../services/consoleStore';
import type { Plan } from '../types/protocol';

const props = defineProps<{ session?: Plan }>();
const target = computed(() => props.session
  ? gestures.value.find(g => g.id === props.session!.gesture_id)
  : gesture.value);
const host = ref<HTMLDivElement>(), modelError = ref(false), contextLost = ref(false);
const failed = computed(() => modelError.value || contextLost.value);
const side = computed(() => props.session?.affected_side ?? affectedSide.value ?? 'right');
const handName = computed(() => side.value === 'right' ? '右手' : '左手');
const active = computed(() => {
  const s = live.value;
  return online.value && s?.running && !s.paused && !s.safety.latched && s.safety.active;
});
const stageLabel = computed(() => {
  const s = live.value;
  if (!s?.running) return preview.value ? '动作预览' : '静息';
  if (!online.value) return '信号中断';
  if (s.paused) return '已暂停';
  return active.value ? 'FES 反馈' : phaseName[s.phase];
});
const amount = computed(() => poseAmount(live.value, preview.value, online.value));
const gestureId = computed(() => target.value?.id ?? 'hand_open');
const fullPreview = computed(() => preview.value && !live.value?.running);

function finishHand(root: Group) {
  root.traverse(node => {
    if (!(node instanceof Mesh)) return;
    node.frustumCulled = false;
    // Keep the native physical materials, including their specular response.
    for (const m of [node.material].flat()) {
      if (!(m instanceof MeshStandardMaterial)) continue;
      if (m.name === 'Warm skin') m.setValues({ color: 0xd9b39b, roughness: .58, metalness: 0 });
      if (m.name === 'Satin nail') m.setValues({ color: 0xecdad0, roughness: .34, metalness: 0 });
    }
  });
}

function release(root: Object3D) {
  root.removeFromParent();
  // The two GLB primitives share a skeleton and may share materials or geometry.
  const resources = new Set<{ dispose(): void }>();
  root.traverse(node => {
    if (!(node instanceof Mesh)) return;
    resources.add(node.geometry);
    for (const m of [node.material].flat()) resources.add(m);
    if (node instanceof SkinnedMesh) resources.add(node.skeleton);
  });
  for (const resource of resources) resource.dispose();
}

function wristMount() {
  const group = new Group();
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 128;
  const ctx = canvas.getContext('2d')!;
  const gradient = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
  gradient.addColorStop(0, '#334155');
  gradient.addColorStop(.45, '#33415599');
  gradient.addColorStop(1, '#33415500');
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 128, 128);
  const map = new CanvasTexture(canvas);
  map.colorSpace = SRGBColorSpace;
  const shadow = new Mesh(new PlaneGeometry(.116, .092),
    new MeshBasicMaterial({ map, transparent: true, opacity: .16, depthWrite: false, toneMapped: false }));
  shadow.rotation.x = -Math.PI / 2;
  shadow.position.y = -.013;

  // A soft bevel over the cut edge. The upper lip flexes, the reference band stays level.
  const profile = [[0, -12], [23, -12], [25, -11], [26, -9], [26, 5], [25, 7], [23, 8], [0, 8]];
  const body = new LatheGeometry(profile.map(([r, y]) => new Vector2(r / 1000, y / 1000)), 64);
  body.scale(1, 1, .8);
  const lip = body.attributes.position.clone();
  for (let i = 0; i < lip.count; i++) {
    if (lip.getY(i) > 0) lip.setY(i, lip.getY(i) + lip.getZ(i) * .54);
  }
  body.morphAttributes.position = [lip];
  const collar = new Mesh(body, new MeshStandardMaterial({ color: 0xd5dde5, roughness: .48 }));
  const band = new Mesh(new CylinderGeometry(.0262, .0262, .002, 64, 1, true),
    new MeshStandardMaterial({ color: 0x94a3b8, roughness: .42, emissive: 0x14b8a6, emissiveIntensity: 0 }));
  band.scale.z = .8;
  band.position.y = -.006;
  group.add(shadow, collar, band);
  return { group, map, collar, band };
}

function studio(renderer: WebGLRenderer) {
  const room = new RoomEnvironment();
  const pmrem = new PMREMGenerator(renderer);
  try {
    return pmrem.fromScene(room, .04, .1, 100, { size: 128 });
  } finally {
    room.dispose();
    pmrem.dispose();
  }
}

let reset = () => {}, resume = () => {}, pause = () => {}, dispose = () => {};
onMounted(() => {
  const el = host.value!;
  const canvas = document.createElement('canvas');
  let renderer: WebGLRenderer;
  try {
    const context = canvas.getContext('webgl2', { antialias: true, alpha: true });
    if (!context) throw new Error('WebGL 2 unavailable');
    renderer = new WebGLRenderer({ canvas, context, alpha: true, antialias: true });
  } catch {
    contextLost.value = true;
    return;
  }
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.toneMapping = ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.02;
  renderer.outputColorSpace = SRGBColorSpace;
  el.append(canvas);

  const scene = new Scene();
  let environment: WebGLRenderTarget | undefined;
  scene.environmentIntensity = .38;
  const camera = new PerspectiveCamera(30, 1, .005, 3);
  const key = new DirectionalLight(0xffe9da, 2.6), rim = new DirectionalLight(0xffffff);
  const neutral = new Color(0xd5e9ff), teal = new Color(0x65d8cf);
  const mount = wristMount();
  const silver = mount.band.material.color.clone(), activeBand = new Color(0x0f766e);
  const pivot = new Group();
  // Keep the rim behind the model at every azimuth and mirror the studio with the hand.
  camera.add(key, rim);
  scene.add(camera, new HemisphereLight(0xfffdfb, 0xdce6f1, .95), mount.group, pivot);

  const orbit = new OrbitControls(camera, canvas);
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  orbit.enablePan = false;
  orbit.minDistance = .18;
  orbit.maxDistance = .7;
  let dragging = false;
  let glide: ((dt: number) => void) | undefined;
  orbit.addEventListener('start', () => { dragging = true; glide = undefined; });
  orbit.addEventListener('end', () => { dragging = false; });
  reset = () => {
    if (dragging) return;
    const view = handView(gestureId.value, side.value, fullPreview.value);
    const start = orbit.target.clone();
    // Interpolate around the wrist, not through it, even on a left/right swap.
    const from = new Spherical().setFromVector3(camera.position.clone().sub(start));
    const to = new Spherical().setFromVector3(view.position.sub(view.target));
    const arc = Math.atan2(Math.sin(to.theta - from.theta), Math.cos(to.theta - from.theta));
    let elapsed = 0;
    glide = dt => {
      elapsed += dt;
      const t = reduced.matches ? 1 : Math.min(1, elapsed / .36);
      // Leave room early as the fingers extend, but ease into the horizontal turn.
      const ease = 1 - (1 - t) ** 4;
      orbit.target.lerpVectors(start, view.target, ease);
      camera.position.setFromSphericalCoords(MathUtils.lerp(from.radius, to.radius, ease),
        MathUtils.lerp(from.phi, to.phi, ease), from.theta + arc * MathUtils.smoothstep(t, 0, 1)).add(orbit.target);
      orbit.update();
      if (t === 1) glide = undefined;
    };
  };
  reset();
  glide?.(1);
  watch([gestureId, side, fullPreview], () => reset());

  let solve: ReturnType<typeof rig> | undefined;
  const loader = new GLTFLoader();
  watch(side, async (value, _, onCleanup) => {
    let stale = false, hand: Group | undefined;
    onCleanup(() => {
      stale = true;
      solve = undefined;
      if (hand) release(hand);
    });
    modelError.value = false;
    try {
      const { scene: root } = await loader.loadAsync(value === 'left' ? '/models/hand_l.glb' : '/models/hand_r.glb');
      if (stale) return release(root);
      hand = root;
      finishHand(hand);
      solve = rig(hand, value);
      solve(gestureId.value, amount.value, 2);
      const sign = value === 'right' ? 1 : -1;
      key.position.set(-4.8 * sign, 2.4, .1);
      rim.position.set(3 * sign, 2, -3);
      mount.group.position.set(-.0015 * sign, 0, .001);
      pivot.add(hand);
    } catch {
      if (!stale) modelError.value = true;
    }
  }, { immediate: true });

  let width = 0, height = 0;
  const resize = new ResizeObserver(() => {
    const w = el.clientWidth, h = el.clientHeight;
    // Re-observing a cached view also fires a resize. Don't clear its canvas.
    if (!w || !h || (w === width && h === height)) return;
    width = w;
    height = h;
    renderer.setSize(w, h);
    camera.aspect = w / h;
    camera.zoom = Math.min(1, camera.aspect / .8);
    camera.updateProjectionMatrix();
  });

  let last = 0, time = 0, feedback = 0;
  function render(now: number) {
    const dt = MathUtils.clamp((now - last) / 1000, 0, .1);
    last = now;
    if (failed.value || !solve) return;
    if (!environment) {
      environment = studio(renderer);
      scene.environment = environment.texture;
    }
    glide?.(dt);
    mount.collar.morphTargetInfluences![0] = solve(gestureId.value, amount.value, dt);
    time += dt;
    const breath = reduced.matches || live.value?.running ? 0 : .004 * Math.sin(time * 1.4);
    pivot.rotation.y = breath;
    feedback = MathUtils.damp(feedback, active.value ? 1 : 0, 14, dt);
    rim.color.lerpColors(neutral, teal, feedback);
    rim.intensity = 1.25 + feedback * .8;
    mount.band.material.color.lerpColors(silver, activeBand, feedback);
    mount.band.material.emissiveIntensity = feedback * (.8 + (reduced.matches ? 0 : .18 * Math.sin(time * 5)));
    renderer.render(scene, camera);
  }

  let visible = false;
  resume = () => {
    visible = true;
    if (contextLost.value) return;
    feedback = active.value ? 1 : 0;
    resize.observe(el);
    last = performance.now();
    renderer.setAnimationLoop(render);
  };
  pause = () => {
    visible = false;
    resize.disconnect();
    renderer.setAnimationLoop(null);
  };
  const lost = () => {
    contextLost.value = true;
    renderer.setAnimationLoop(null);
    environment?.dispose();
    environment = undefined;
    scene.environment = null;
  };
  const restored = () => {
    contextLost.value = false;
    if (visible) resume();
  };
  canvas.addEventListener('webglcontextlost', lost);
  canvas.addEventListener('webglcontextrestored', restored);
  resume();
  dispose = () => {
    pause();
    canvas.removeEventListener('webglcontextlost', lost);
    canvas.removeEventListener('webglcontextrestored', restored);
    environment?.dispose();
    release(mount.group);
    mount.map.dispose();
    orbit.dispose();
    renderer.dispose();
    if (!contextLost.value && renderer.extensions.has('WEBGL_lose_context')) renderer.forceContextLoss();
    canvas.remove();
  };
});
onActivated(() => resume());
onDeactivated(() => pause());
onUnmounted(() => dispose());
</script>

<template>
  <div class="hand-view">
    <div class="section-header">
      <div class="row"><slot :target="target" :hand-name="handName" /></div>
      <div class="hand-actions" v-if="!failed">
        <button type="button" class="text-action" v-if="!live?.running" @click="preview = !preview">
          {{ preview ? '还原静息' : '预览动作' }}
        </button>
        <button type="button" class="text-action" @click="reset()">重置视角</button>
      </div>
    </div>
    <div class="stage">
      <div ref="host" class="render" role="img" :aria-label="handName + ' · ' + target?.name + ' · ' + stageLabel"></div>
      <div class="fallback" v-if="failed" role="status">
        <strong>{{ handName }} · {{ target?.name }} · {{ stageLabel }}</strong>
        3D 预览不可用，请检查 WebGL 2 或模型文件
      </div>
    </div>
  </div>
</template>

<style scoped>
.hand-view { display: flex; flex-direction: column; gap: 12px; min-height: 230px; }
.section-header { min-height: 28px; }
.hand-actions { display: flex; gap: 4px; }
.stage {
  flex: 1;
  position: relative;
  overflow: hidden;
  background: #F8FAFC;
  border: 1px solid var(--line);
  border-radius: 6px;
}
.render, .fallback { position: absolute; inset: 0; }
.render :deep(canvas) { display: block; cursor: grab; }
.render :deep(canvas:active) { cursor: grabbing; }
.fallback {
  display: grid;
  place-content: center;
  justify-items: center;
  gap: 6px;
  padding: 12px;
  background: #F8FAFC;
  color: var(--muted);
}
</style>
