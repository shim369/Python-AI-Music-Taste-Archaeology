// Where the arm and the needle are. One pure function drives the camera, the tonearm and
// the record.

export interface DeckState {
  tilt: number; // 0 = seen from straight above, 1 = tilted view
  over: number; // 0 = arm on its rest, 1 = arm above the grooves
  lift: number; // 1 = needle up, 0 = needle on the record
  groove: number; // 0..1 from the outer to the inner groove: the start of the song
}

const clamp = (x: number) => Math.min(1, Math.max(0, x));
const smooth = (x: number) => {
  const t = clamp(x);
  return t * t * (3 - 2 * t);
};
const phase = (x: number, from: number, to: number) => smooth((x - from) / (to - from));

// `landing` runs from 0 (arm on its rest) to 1 (needle on the record).
export function deckAt(landing: number, groove: number): DeckState {
  return { tilt: smooth(landing), over: phase(landing, 0.1, 0.72), lift: 1 - phase(landing, 0.72, 1), groove };
}

// The groove `song` (0..1) of the way through a track, on a record of `count` tracks.
export function grooveOf(index: number, count: number, song = 0): number {
  return (index + 0.05 + 0.85 * song) / count;
}
