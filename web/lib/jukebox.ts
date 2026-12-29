// Layout and choreography of the jukebox: one record per month in a rack. The chosen one is
// lifted out, carried along the beam and laid on the player; then the needle comes down.

export const RACK_SPACING = 0.95;
export const WINDOW = 12; // records shown in the rack at once
const PLACES = 4; // the rack is never shorter than this, however few months there are
const RACK_RIGHT = 2.5; // the last place, always next to the player
export const PLATTER = { x: 6.2, y: 0.57, z: 0.6 };
export const HIGH = 4.5; // clear of the records that stay in the rack

// Seconds after a month is chosen.
export const LIFT_AT = 0.4; // until then the needle leaves the record before
export const CARRY_AT = 1.5;
export const LOWER_AT = 2.4;
export const NEEDLE_AT = 3.3;

export interface Pose {
  x: number;
  y: number;
  z: number;
  // 0 = standing in the rack (facing sideways), 1 = facing the viewer, 2 = lying flat.
  face: number;
}

// Which months are in the rack: a window of WINDOW months that contains `selected`.
export function rackWindow(count: number, selected: number): { start: number; end: number } {
  if (count <= WINDOW) return { start: 0, end: count };
  const start = Math.min(Math.max(0, selected - Math.floor(WINDOW / 2)), count - WINDOW);
  return { start, end: start + WINDOW };
}

export const rackPlaces = (slots: number) => Math.max(PLACES, slots);

export function rackX(slot: number, slots: number): number {
  return RACK_RIGHT - (rackPlaces(slots) - 1 - slot) * RACK_SPACING;
}

export const rackPose = (slot: number, slots: number): Pose => ({ x: rackX(slot, slots), y: 1.65, z: 0, face: 0 });

// Where a record heads for, `at` seconds after the choice. It depends on where the record is
// now, so that it only turns above the rack and never cuts through its neighbours.
export function targetFor(now: Pose, slot: number, slots: number, chosen: boolean, at: number): Pose {
  const home = rackPose(slot, slots);
  if (at < LIFT_AT) return now.face > 1.5 ? { ...PLATTER, face: 2 } : home;
  if (!chosen) {
    if (Math.abs(now.x - home.x) > 0.1) return { x: now.y > 3 ? home.x : now.x, y: HIGH, z: -0.9, face: 1 };
    return now.face > 0.15 ? { ...home, y: HIGH } : home;
  }
  if (at < CARRY_AT) return { x: now.y > 3 ? home.x : now.x, y: HIGH, z: PLATTER.z, face: now.y > 3 ? 1 : now.face };
  if (at < LOWER_AT) return { x: PLATTER.x, y: HIGH, z: PLATTER.z, face: 1 };
  return { ...PLATTER, face: 2 };
}

// Exponential approach, frame-rate independent.
export function approach(current: number, target: number, dt: number, speed = 6): number {
  return target + (current - target) * Math.exp(-speed * dt);
}
