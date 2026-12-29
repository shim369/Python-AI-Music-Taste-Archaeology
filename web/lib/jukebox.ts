// What stands where in the jukebox: twelve month keys for one year, and that year's records
// side by side behind the glass. The chosen record faces the viewer in the middle; the others
// stand edge-on to its left (earlier months) and right (later months). Changing the month
// flips through the records in between, so they never cross each other.

export interface MonthSongs {
  month: string; // YYYY-MM
  track_ids: number[];
}

const yearOf = (month: string) => month.slice(0, 4);
export const monthNumber = (month: string) => Number(month.slice(5));

export function withSongs<T extends MonthSongs>(months: T[]): T[] {
  return months.filter((m) => m.track_ids.length > 0);
}

export function yearsOf(months: MonthSongs[]): string[] {
  return [...new Set(withSongs(months).map((m) => yearOf(m.month)))].sort();
}

export function recordsOf<T extends MonthSongs>(months: T[], year: string): T[] {
  return withSongs(months).filter((m) => yearOf(m.month) === year);
}

// Turning to another year keeps the month where it has a record, or takes the year's last one.
export function monthInYear(months: MonthSongs[], year: string, month: string): string | null {
  const records = recordsOf(months, year);
  return (records.find((m) => m.month.slice(5) === month.slice(5)) ?? records.at(-1))?.month ?? null;
}

// Title cards ---------------------------------------------------------------

export const CARDS = 8;
export const pageCount = (songs: number) => Math.max(1, Math.ceil(songs / CARDS));

// Long names get smaller type on two lines. Kanji and kana are twice as wide as latin letters.
export function isLong(title: string): boolean {
  return [...title].reduce((width, c) => width + (c.charCodeAt(0) > 0xff ? 2 : 1), 0) > 24;
}

// Behind the glass ----------------------------------------------------------

export const RADIUS = 1.3;
export const WINDOW_HEIGHT = 2.98;
export const WINDOW_CORNER = 0.81; // the upper corners, the same as --corner in globals.css
const SLOT_GAP = 0.55;
const EDGE = 0.62; // between the last record and the side of the window
const YAW = 1.17; // how far a waiting record is turned away
const FRONT = -0.4;
const BACK = -1.05;

export interface Pose {
  x: number;
  z: number;
  yaw: number;
}

export interface Rack {
  first: number; // x of the first waiting record on either side
  gap: number;
}

export function rackFor(halfWidth: number, records: number): Rack {
  const first = Math.min(2.08, Math.max(1.5, halfWidth * 0.41));
  return { first, gap: Math.min(SLOT_GAP, Math.max(0.05, halfWidth - EDGE - first) / Math.max(1, records - 2)) };
}

// `offset` counts records from the middle and may lie between two places.
export function poseAt(offset: number, { first, gap }: Rack): Pose {
  const side = Math.sign(offset);
  const away = Math.abs(offset);
  if (away >= 1) return { x: side * (first + (away - 1) * gap), z: BACK, yaw: -side * YAW };
  // Turning runs ahead of moving, so the leaving and the coming record pass without touching.
  return { x: side * first * away, z: FRONT + (BACK - FRONT) * away, yaw: -side * YAW * Math.sin((Math.min(1, away * 1.4) * Math.PI) / 2) };
}

// Seconds to flip from one record to another; far months take longer, but not endlessly.
export const travelTime = (from: number, to: number) => (from === to ? 0 : Math.min(2.4, 0.95 + 0.17 * Math.abs(to - from)));

export function travel(from: number, to: number, at: number): number {
  const time = travelTime(from, to);
  if (at >= time) return to;
  const t = Math.max(0, at / time);
  return from + (to - from) * (t < 0.5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2);
}
