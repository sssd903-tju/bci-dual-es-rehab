<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue';
import { Box, RotateCcw, Move3d } from 'lucide-vue-next';
import { Scene, PerspectiveCamera, WebGLRenderer, HemisphereLight, DirectionalLight, Mesh, MeshStandardMaterial, Group, Color, SkinnedMesh } from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { rig } from '../services/handPoses';
import { affectedSide, gestureId, gesture, preview, live, phaseName, online } from '../services/consoleStore';
const host = ref<HTMLDivElement>(), modelError = ref(false), contextLost = ref(false);
const failed = computed(() => modelError.value || contextLost.value);
const side = computed(() => affectedSide.value ?? 'right');
const active = computed(() => online.value && live.value?.safety.active);
const stageLabel = computed(() => {
  const s = live.value;
  if (!s?.running) return preview.value ? '动作预览' : '静息';
  if (!online.value) return '信号中断';
  if (s.paused) return '已暂停';
  return active.value ? 'FES 反馈' : phaseName[s.phase];
});
const amount = computed(() => {
  const s = live.value;
  if (!s?.running)
    return preview.value ? 1 : 0;
  if (s.paused || !online.value)
    return 0;
  if (s.phase === 'cue')
    return .35;
  if (s.phase === 'imagery')
    return s.mi.confidence * .55;
  return active.value ? 1 : 0;
});
let reset = () => { }, dispose = () => { };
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
  el.append(canvas);
  const camera = new PerspectiveCamera(30, 1, .005, 3), scene = new Scene();
  const orbit = new OrbitControls(camera, canvas);
  orbit.enableDamping = true;
  orbit.enablePan = false;
  orbit.minDistance = .22;
  orbit.maxDistance = .7;
  reset = () => {
    orbit.target.set(0, .061, 0);
    camera.position.set(side.value === 'right' ? -.145 : .145, .108, .316);
    orbit.update();
  };
  reset();
  const key = new DirectionalLight(0xfff6ee, 2.05), rim = new DirectionalLight(0xd5e9ff, 2.3);
  key.position.set(2, 4, 3);
  rim.position.set(-3, 2, -2);
  scene.add(new HemisphereLight(0xfffdfb, 0xdce6f1, 1.65), key, rim);
  const skin = new MeshStandardMaterial({ color: 0xdfb496, roughness: .73 });
  const normal = skin.color.clone(), stim = new Color(0x94d6c8);
  let hand: Group | undefined, solve: ReturnType<typeof rig> | undefined, token = 0;
  function releaseMaterials(mesh: Mesh) {
    const materials = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
    for (const material of materials) {
      if (material !== skin) material.dispose();
    }
  }
  function release(root?: Group) {
    root?.traverse(m => { if (m instanceof Mesh) {
      releaseMaterials(m);
      m.geometry.dispose();
      if (m instanceof SkinnedMesh)
        m.skeleton.dispose();
    } });
    if (root)
      scene.remove(root);
  }
  const stop = watch(side, async (value) => {
    const id = ++token;
    modelError.value = false;
    release(hand);
    hand = undefined;
    solve = undefined;
    try {
      const gltf = await new GLTFLoader().loadAsync(value === 'left' ? '/models/hand_l.glb' : '/models/hand_r.glb');
      if (token !== id) {
        release(gltf.scene);
        return;
      }
      hand = gltf.scene;
      hand.traverse(m => { if (m instanceof Mesh) {
        releaseMaterials(m);
        m.material = skin;
        m.frustumCulled = false;
      } });
      solve = rig(hand, value);
      scene.add(hand);
      reset();
    }
    catch {
      if (token === id) {
        release(hand);
        hand = undefined;
        solve = undefined;
        modelError.value = true;
      }
    }
  }, { immediate: true });
  const resize = new ResizeObserver(() => {
    const w = el.clientWidth, h = el.clientHeight;
    if (!w || !h)
      return;
    renderer.setSize(w, h);
    camera.aspect = w / h;
    // Preserve the open hand's horizontal field of view in tall calibration panes.
    camera.zoom = Math.min(1, camera.aspect / .8);
    camera.updateProjectionMatrix();
  });
  resize.observe(el);
  const lost = () => { contextLost.value = true; };
  const restored = () => { contextLost.value = false; };
  canvas.addEventListener('webglcontextlost', lost);
  canvas.addEventListener('webglcontextrestored', restored);
  let last = performance.now();
  renderer.setAnimationLoop(now => {
    if (failed.value) return;
    const dt = Math.max(0, Math.min(.1, (now - last) / 1000));
    last = now;
    solve?.(gestureId.value, amount.value, dt);
    skin.color.lerp(active.value ? stim : normal, .12);
    orbit.update();
    renderer.render(scene, camera);
  });
  dispose = () => {
    token++;
    stop();
    resize.disconnect();
    canvas.removeEventListener('webglcontextlost', lost);
    canvas.removeEventListener('webglcontextrestored', restored);
    renderer.setAnimationLoop(null);
    release(hand);
    skin.dispose();
    orbit.dispose();
    renderer.dispose();
    if (!contextLost.value && renderer.extensions.has('WEBGL_lose_context')) renderer.forceContextLoss();
    canvas.remove();
  };
});
onUnmounted(() => dispose());
</script>

<template>
  <div class="stage">
    <div ref="host" class="render"></div>
    <div class="fallback" v-if="failed" role="status"><Box/><b>{{gesture?.name}}</b>3D 预览不可用，请检查 WebGL 2 或模型文件</div>
    <div class="stage-label">
      <span class="badge" :class="{teal:active}">
        {{side==='right'?'右手':'左手'}}
        ·
        {{stageLabel}}
      </span>
    </div>
    <div class="stage-actions" v-if="!failed">
      <button v-if="!live?.running" @click="preview=!preview">{{preview?'还原静息':'预览动作'}}</button>
      <button aria-label="重置视角" title="重置视角" @click="reset()"><RotateCcw/></button>
    </div>
    <div class="target"><strong>CH{{gesture?.channel}}</strong> {{gesture?.muscle}}</div>
    <small class="orbit" v-if="!failed"><Move3d/> 拖动旋转 · 滚轮缩放</small>
  </div>
</template>
