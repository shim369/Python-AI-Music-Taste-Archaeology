// Layout and animation targets for the jukebox: one record per month in a rack, the
// chosen one lifted by the gantry and then laid on the player.

export const RACK_SPACING = 0.95;
export const WINDOW = 12; // records shown in the rack at once
export const PLATTER = { x: 6.2, y: 0.55, z: 0.6 };

export type Stage = "rack" | "lifted" | "playing";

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

export function rackX(slot: number, slots: number): number {
  return (slot - (slots - 1) / 2) * RACK_SPACING - 1.2;
}

export function poseFor(slot: number, slots: number, chosen: boolean, stage: Stage): Pose {
  const x = rackX(slot, slots);
  if (!chosen || stage === "rack") return { x, y: 1.65, z: 0, face: 0 };
  if (stage === "lifted") return { x: x + 0.4, y: 4.0, z: 1.2, face: 1 };
  return { ...PLATTER, face: 2 };
}

// Exponential approach, frame-rate independent.
export function approach(current: number, target: number, dt: number, speed = 6): number {
  return target + (current - target) * Math.exp(-speed * dt);
}
