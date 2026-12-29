// Scroll progress -> what the record player does. One pure function drives the camera, the
// tonearm, the record and the sound, so they can never disagree about where the needle is.
//
//   intro            SIDE A tracks        flip            SIDE B tracks
//   arm swings in,   needle walks inward  needle lifts,   needle walks inward again
//   needle lowers    one band per track   record turns

import type { Side } from "./tracklist";

// Scroll lengths, in units of one track.
export const INTRO = 1;
export const FLIP = 1;

export interface DeckState {
  tilt: number; // 0 = seen from straight above, 1 = tilted view
  over: number; // 0 = arm on its rest, 1 = arm above the grooves
  lift: number; // 1 = needle up, 0 = needle on the record
  groove: number; // 0..1 from the outer to the inner groove of the side facing up
  flip: number; // 0 = SIDE A up, 1 = SIDE B up
  side: Side;
  index: number; // track under the needle, or -1 while the needle is up
}

export interface Sides {
  a: number; // number of tracks on SIDE A
  b: number;
}

const clamp = (x: number) => Math.min(1, Math.max(0, x));
const smooth = (x: number) => {
  const t = clamp(x);
  return t * t * (3 - 2 * t);
};
const phase = (x: number, from: number, to: number) => smooth((x - from) / (to - from));

export function deckLength({ a, b }: Sides): number {
  return INTRO + a + (a > 0 && b > 0 ? FLIP : 0) + b;
}

export function deckAt(progress: number, sides: Sides): DeckState {
  const { a, b } = sides;
  const first: Side = a > 0 ? "A" : "B";
  let u = clamp(progress) * deckLength(sides);

  if (a + b === 0 || u < INTRO) {
    const t = a + b === 0 ? 0 : u / INTRO;
    return {
      tilt: smooth(t),
      over: phase(t, 0.1, 0.72),
      lift: 1 - phase(t, 0.72, 1),
      groove: 0,
      flip: first === "A" ? 0 : 1,
      side: first,
      index: -1,
    };
  }
  u -= INTRO;
  const down = { tilt: 1, over: 1, lift: 0 };

  if (a > 0) {
    if (u < a || b === 0) {
      return { ...down, groove: clamp(u / a), flip: 0, side: "A", index: Math.min(a - 1, Math.floor(u)) };
    }
    u -= a;
    if (u < FLIP) {
      const t = u / FLIP;
      return {
        tilt: 1,
        over: 1 - phase(t, 0.08, 0.35) + phase(t, 0.65, 0.88),
        lift: Math.max(1 - phase(t, 0.88, 1), 0) * phase(t, 0, 0.1),
        groove: t < 0.5 ? 1 : 0,
        flip: phase(t, 0.22, 0.78),
        side: t < 0.5 ? "A" : "B",
        index: -1,
      };
    }
    u -= FLIP;
  }
  return { ...down, groove: clamp(u / b), flip: 1, side: "B", index: a + Math.min(b - 1, Math.floor(u)) };
}

// Scroll progress that puts the needle a little way into a track, for jumping to it.
export function progressForTrack(index: number, sides: Sides): number {
  const { a, b } = sides;
  const flip = a > 0 && b > 0 && index >= a ? FLIP : 0;
  return (INTRO + index + flip + 0.3) / deckLength(sides);
}
