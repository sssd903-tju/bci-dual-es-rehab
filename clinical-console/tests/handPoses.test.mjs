import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import { Vector3 } from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { poses, rig } from '../src/services/handPoses.ts';

for (const side of ['left', 'right']) {
  test(side + ' hand resolves all gesture poses and brings the pinch fingertips together', async () => {
    const bytes = await readFile(new URL('../public/models/hand_' + side[0] + '.glb', import.meta.url));
    const { scene } = await new GLTFLoader().parseAsync(Uint8Array.from(bytes).buffer, '');
    const solve = rig(scene, side);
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
}
