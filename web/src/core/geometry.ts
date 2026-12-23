// Turns seven points on a dial into a reading. The same steps as `domain/geometry.py`;
// `core.test.ts` checks both against shared values.

export type Point = readonly [number, number];
/** Pivot, tip, then the scale at 0, 1/4, 1/2, 3/4 and the end. */
export type DialPoints = readonly Point[];

export class UnreadableDial extends Error {}

const STEPS = 4;
const TURN = 2 * Math.PI;

const angle = (from: Point, to: Point) => Math.atan2(to[1] - from[1], to[0] - from[0]);
const around = (value: number) => ((value % TURN) + TURN) % TURN;

/** Where the needle is on the scale: 0 at the start, 1 at the end. */
export function readDial(points: DialPoints): number {
  const [pivot, tip, ...scale] = points;
  if (!pivot || !tip || scale.length !== STEPS + 1) throw new UnreadableDial("seven points are needed");
  const angles = scale.map((p) => angle(pivot, p));
  const at = [0];
  for (let i = 1; i <= STEPS; i++) {
    const step = around(angles[i]! - angles[i - 1]!);
    if (!(step > 0.02 && step < Math.PI)) throw new UnreadableDial("the scale points are not in order");
    at.push(at[i - 1]! + step);
  }
  const length = at[STEPS]!;
  if (length > TURN) throw new UnreadableDial("the scale is longer than a full turn");
  let needle = around(angle(pivot, tip) - angles[0]!);
  // A needle that rests just below zero is in the gap between the end and the start
  if (needle > length + (TURN - length) / 2) needle -= TURN;
  let piece = 0;
  while (piece < STEPS - 1 && needle > at[piece + 1]!) piece++;
  return (piece + (needle - at[piece]!) / (at[piece + 1]! - at[piece]!)) / STEPS;
}

/** How far the reading may be off, from how sure the model is of each point. */
export function readingSpread(points: DialPoints, spread: readonly number[]): number {
  const base = readDial(points);
  let total = 0;
  spread.forEach((sigma, i) => {
    const step = Math.max(sigma, 1e-6);
    for (const [dx, dy] of [[step, 0], [0, step]] as const) {
      const moved = points.map((p, k): Point => (k === i ? [p[0] + dx, p[1] + dy] : p));
      try {
        total += (readDial(moved) - base) ** 2;
      } catch {
        total += 1;
      }
    }
  });
  return Math.sqrt(total);
}

const MOST_DOUBT = 0.06;
const GUESS_ROOM = 0.1;

export interface Trusted {
  fraction: number;
  spread: number;
}

/** The reading, or null if the picture should not be believed. The same rule as in `services/eye.py`. */
export function trusted(points: DialPoints, spread: readonly number[], guess: number): Trusted | null {
  try {
    const fraction = readDial(points);
    const sigma = readingSpread(points, spread);
    const doubt = Math.hypot(sigma, Math.max(0, Math.abs(fraction - guess) - GUESS_ROOM));
    return doubt < MOST_DOUBT ? { fraction, spread: sigma } : null;
  } catch {
    return null;
  }
}
