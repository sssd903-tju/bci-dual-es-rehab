import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import { PerspectiveCamera, Raycaster, Vector3 } from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { handView, poseAmount, poses, rig } from '../src/services/handPoses.ts';

async function loadHand(side) {
  const bytes = await readFile(new URL('../public/models/hand_' + side[0] + '.glb', import.meta.url));
  const { scene } = await new GLTFLoader().parseAsync(Uint8Array.from(bytes).buffer, '');
  return { scene, solve: rig(scene, side) };
}

test('imagery holds the cue until the first valid MI window, including a valid zero', () => {
  const state = { running: true, phase: 'cue', mi: { valid: false, confidence: 0 }, safety: { active: false } };
  assert.equal(poseAmount(state, false, true), .35);
  state.phase = 'imagery';
  assert.equal(poseAmount(state, false, true), .35);
  state.mi.valid = true;
  assert.equal(poseAmount(state, false, true), 0);
  state.mi.confidence = 1;
  assert.equal(poseAmount(state, false, true), .55);
  state.phase = 'feedback';
  state.safety.active = true;
  assert.equal(poseAmount(state, false, true), 1);
  assert.equal(poseAmount(state, false, false), 0);
  state.paused = true;
  assert.equal(poseAmount(state, false, true), 0);
});

test('wrist extension and collar motion match after 100 ms at 60 and 120 Hz', async () => {
  const { scene, solve } = await loadHand('right');
  function advance(hz) {
    solve('hand_open', 1, 4);
    let lip;
    for (let i = 0; i < hz / 10; i++) lip = solve('wrist_extension', 1, 1 / hz);
    const tip = scene.getObjectByName('Index_Tip_R').getWorldPosition(new Vector3());
    return { tip, lip };
  }
  const a = advance(60), b = advance(120);
  assert.ok(a.tip.distanceTo(b.tip) < 1e-6);
  assert.ok(a.lip > 0 && a.lip < 1 && Math.abs(a.lip - b.lip) < 1e-6);
});

for (const side of ['left', 'right']) {
  test(side + ' hand resolves all gesture poses and brings the pinch fingertips together', async () => {
    const { scene, solve } = await loadHand(side);
    const tip = name => scene.getObjectByName(name + '_Tip_' + side[0].toUpperCase()).getWorldPosition(new Vector3());
    const separations = {};
    for (const id of Object.keys(poses)) {
      solve(id, 1, 2);
      scene.updateMatrixWorld(true);
      scene.traverse(node => {
        if (node.isBone) assert.ok(Math.abs(1 - node.quaternion.length()) < 1e-5);
      });
      separations[id] = tip('Index').distanceTo(tip('Thumb'));
    }
    assert.ok(separations.pinch_grip < .01);
    assert.ok(separations.hand_open > separations.rest);
    assert.ok(separations.tripod_grasp < separations.full_grasp);
  });

  test(side + ' presets contain the skinned hand and leave the pinch opening visible', async () => {
    const { scene, solve } = await loadHand(side);
    // Narrowest supported field of view, before the stage applies portrait zoom compensation.
    const camera = new PerspectiveCamera(30, .8, .005, 3);
    const point = new Vector3();
    for (const id of Object.keys(poses).filter(id => id !== 'rest')) {
      for (const preview of [false, true]) {
        const { position, target } = handView(id, side, preview);
        camera.position.copy(position);
        camera.lookAt(target);
        camera.updateMatrixWorld();
        for (const amount of preview ? [1] : [0, .35, .7, 1]) {
          solve(id, amount, 2);
          scene.updateMatrixWorld(true);
          let edge = 0;
          scene.traverse(mesh => {
            if (!mesh.isMesh) return;
            for (let i = 0; i < mesh.geometry.attributes.position.count; i++) {
              mesh.localToWorld(mesh.getVertexPosition(i, point)).project(camera);
              edge = Math.max(edge, Math.abs(point.x), Math.abs(point.y));
            }
          });
          assert.ok(edge < .95, id + ' clipped at ' + amount);
        }
        if (id === 'pinch_grip') {
          const centre = new Vector3();
          const loop = ['Index_Proximal', 'Index_Intermediate', 'Index_Distal', 'Index_Tip', 'Thumb_Distal', 'Thumb_Proximal'];
          for (const bone of loop) {
            centre.add(scene.getObjectByName(bone + '_' + side[0].toUpperCase()).getWorldPosition(point));
          }
          centre.divideScalar(loop.length).project(camera);
          const ray = new Raycaster();
          ray.setFromCamera(centre, camera);
          assert.equal(ray.intersectObject(scene).length, 0);
        }
      }
    }
  });
}
