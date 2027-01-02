import { Bone, Euler, Object3D, Quaternion, Vector3 } from 'three';
import type { GestureId, Side, State } from '../types/protocol';

// In the upright rig, +X is the right thumb, +Z is palmar and the wrist is at the origin.
// View angles (degrees), distance and orbit centre (metres). Look through the pinch from
// the radial side, above the other fingertips. Keep the wrist near profile in extension.
const views: Record<GestureId, [azimuth: number, elevation: number, radius: number, x: number, y: number, z: number]> = {
  hand_open:       [-17,  9, .365, .006, .065,  .002],
  full_grasp:      [-32, 16, .260,    0, .037,  .012],
  pinch_grip:      [103, 17, .329, .005, .059,  .012],
  wrist_extension: [ 75,  9, .326,    0, .047, -.035],
  tripod_grasp:    [ 28, 27, .274, .002, .043,  .016]
};

export function handView(id: GestureId, side: Side, preview: boolean) {
  const [azimuth, elevation, radius, x, y, z] = views[id];
  const sign = side === 'right' ? 1 : -1;
  const degrees = Math.PI / 180;
  // In a live trial leave room for the whole trajectory without zooming with confidence.
  const centreZ = id === 'wrist_extension' ? -.021 : .006;
  const target = new Vector3(sign * x, preview ? y : .061, preview ? z : centreZ);
  const offset = new Vector3().setFromSphericalCoords(preview ? radius : .365,
    (90 - elevation) * degrees, sign * azimuth * degrees);
  return { target, position: offset.add(target) };
}

export function poseAmount(state: State | undefined, preview: boolean, online: boolean) {
  if (!state?.running) return preview ? 1 : 0;
  if (state.paused || !online) return 0;
  // A missing first MI window is not a measurement of zero confidence.
  if (state.phase === 'cue' || (state.phase === 'imagery' && !state.mi.valid)) return .35;
  if (state.phase === 'imagery') return state.mi.confidence * .55;
  return state.safety.active ? 1 : 0;
}

// Radians relative to the XR rig. Finger tuples: spread, MCP, PIP, DIP.
// The mesh already has PIP and DIP flexion at bind time.
type Finger = [number, number, number, number];
interface Pose {
  wrist: number;
  thumb: [number, number, number, number, number, number, number];
  fingers: [Finger, Finger, Finger, Finger];
}
const relaxed: Pose['fingers'] = [[-.11, .45, .1, .04], [.055, .34, .24, .08], [.13, .42, .28, .12], [.18, .45, .32, .15]];
export const poses: Record<GestureId | 'rest', Pose> = {
  rest: { wrist: 0, thumb: [-.07, .15, .15, -.12, .08, -.21, .06], fingers: relaxed },
  hand_open: { wrist: 0, thumb: [.1, 0, -.02, .03, -.09, -.08, 0], fingers: [
      [.04, .27, -.45, -.25], [.03, .08, -.26, -.31], [.06, .11, -.3, -.24], [-.01, .04, -.35, -.19]
    ] },
  full_grasp: { wrist: 0, thumb: [-.2, .36, .19, -.96, .13, -1.02, .11], fingers: [
      [-.21, 1.55, 1, .47], [.04, 1.3, 1.18, .68], [.12, 1.43, 1.16, .67], [.2, 1.4, 1.18, .66]
    ] },
  pinch_grip: { wrist: 0, thumb: [-.22, .53, .05, -.5, .19, -.74, .19], fingers: [
      [-.26, .98, .64, .22], [.02, .34, .2, .1], [.12, .46, .28, .15], [.21, .56, .38, .18]
    ] },
  wrist_extension: { wrist: -.82, thumb: [-.07, .16, .12, -.08, .07, -.2, .02], fingers: relaxed },
  tripod_grasp: { wrist: 0, thumb: [-.247, .483, .115, -.684, .2, -.85, .178], fingers: [
      [-.32, 1.1, .61, .22], [.18, .99, .7, .22], [.09, 1.18, .86, .51], [.17, 1.24, .96, .53]
    ] }
};

function offsets(p: Pose) {
  const t = p.thumb;
  const rotations: Record<string, [number, number, number]> = {
    Wrist: [0, 0, p.wrist], Thumb_Metacarpal: [t[0], t[1], t[2]], Thumb_Proximal: [t[3], 0, t[4]], Thumb_Distal: [t[5], 0, t[6]]
  };
  const names = ['Index', 'Middle', 'Ring', 'Little'];
  p.fingers.forEach(([x, z, b, c], i) => {
    rotations[names[i] + '_Proximal'] = [x, 0, z];
    rotations[names[i] + '_Intermediate'] = [0, 0, b];
    rotations[names[i] + '_Distal'] = [0, 0, c];
  });
  return rotations;
}

const rotationsByPose = new Map(Object.entries(poses).map(([id, pose]) => [id, offsets(pose)]));
const jointNames = new Set(Object.keys(rotationsByPose.get('rest')!));

export function rig(root: Object3D, side: Side) {
  const sign = side === 'right' ? 1 : -1;
  const joints: {
    bone: Bone;
    targets: Map<string, Quaternion>;
  }[] = [];
  const wrist = root.getObjectByName('Wrist_' + (sign === 1 ? 'R' : 'L'));
  if (!(wrist instanceof Bone)) throw Error('手部模型缺少腕关节');
  // Put local +Y upright and the palmar normal toward the viewer.
  const inverseWrist = wrist.getWorldQuaternion(new Quaternion()).invert();
  root.quaternion.setFromAxisAngle(new Vector3(0, 1, 0), sign * Math.PI / 2).multiply(inverseWrist);
  root.position.sub(wrist.getWorldPosition(new Vector3()));
  root.traverse(bone => {
    if (!(bone instanceof Bone))
      return;
    const name = bone.name.slice(0, -2);
    if (!jointNames.has(name)) return;
    const bind = bone.quaternion.clone();
    const targets = new Map<string, Quaternion>();
    for (const [id, rotations] of rotationsByPose) {
      const [x, y, z] = rotations[name];
      targets.set(id, bind.clone().multiply(new Quaternion().setFromEuler(new Euler(x, y * sign, z * sign))));
    }
    joints.push({ bone, targets });
  });
  const tmp = new Quaternion();
  let extension = 0;
  return (id: GestureId, amount: number, dt: number) => {
    // Exponential damping in seconds, independent of the display refresh rate.
    const blend = 1 - Math.exp(-12 * dt);
    for (const { bone, targets } of joints) {
      const rest = targets.get('rest')!;
      tmp.copy(rest).slerp(targets.get(id) ?? rest, amount);
      bone.quaternion.slerp(tmp, blend);
    }
    // Keep the collar lip in step with the wrist, including during gesture changes.
    extension += ((id === 'wrist_extension' ? amount : 0) - extension) * blend;
    return extension;
  };
}
