// Turntable layout in scene units (the plinth is 9 x 6.6), shared by the 3D scene and
// its tests.

export const DISC_CENTER = { x: -1, z: 0 };
export const DISC_RADIUS = 2.7;
export const PIVOT = { x: 3.2, z: -2.1 };
export const ARM_LENGTH = 4.0;
export const GROOVE_OUTER = 2.55;
export const GROOVE_INNER = 1.05;
export const REST_RADIUS = 3.85; // needle parked just off the record
export const PROGRESS_RADIUS = 3.15;

// Yaw (rotation about +y) of a tonearm pointing along local +x that puts the stylus
// `radius` away from the disc centre, on the viewer's (+z) side of the pivot-centre line.
export function armYaw(radius: number): number {
  const dx = DISC_CENTER.x - PIVOT.x;
  const dz = DISC_CENTER.z - PIVOT.z;
  const d = Math.hypot(dx, dz);
  const cos = (d * d + ARM_LENGTH * ARM_LENGTH - radius * radius) / (2 * d * ARM_LENGTH);
  const alpha = Math.acos(Math.min(1, Math.max(-1, cos)));
  // three.js yaw turns +x towards -z, so a direction angle φ in the x/z plane is yaw -φ.
  return -(Math.atan2(dz, dx) - alpha);
}

// Where the stylus ends up for a given yaw (same convention as three.js).
export function stylus(yaw: number): { x: number; z: number } {
  return { x: PIVOT.x + Math.cos(yaw) * ARM_LENGTH, z: PIVOT.z - Math.sin(yaw) * ARM_LENGTH };
}

// Radius of a position on the record, 0 = outer groove, 1 = inner groove.
export function grooveRadius(groove: number): number {
  return GROOVE_OUTER + (GROOVE_INNER - GROOVE_OUTER) * groove;
}

// The track (0-based, within one side of `count` tracks) whose grooves lie at a radius.
// The rim counts as the first track and the label as the last one.
export function bandAt(radius: number, count: number): number {
  const groove = (radius - GROOVE_OUTER) / (GROOVE_INNER - GROOVE_OUTER);
  return Math.min(count - 1, Math.max(0, Math.floor(groove * count)));
}
