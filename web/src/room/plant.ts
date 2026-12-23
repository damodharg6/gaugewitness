// Plays the recording of the real plant and applies the attacks, as `gaugewitness_plant/plant.py` does.

import { CALM, ScreenAttack, type Fault, type Lie } from "../core/tamper";

export const WATCHED = "P1_PIT01";
const COPY = "P4_ST_PT01";
export const TOP = 2.5; // bar, the end of the gauge's scale
export const AMOUNTS: Record<Lie, number> = { freeze: 0, replay: 0, shift: -0.3, drift: 0.1, scale: 0.8 };

export interface Story {
  sensors: string[];
  rows: Float32Array[]; // one per second
  calmEnd: number;
  pushStart: number;
  note: string;
}

interface StoryCard {
  sensors: string[];
  seconds: number;
  low: number[];
  step: number[];
  calmEnd: number;
  pushStart: number;
  note: string;
}

export function openStory(card: StoryCard, data: ArrayBuffer): Story {
  const numbers = new Uint16Array(data);
  const wide = card.sensors.length;
  if (numbers.length !== wide * card.seconds) throw new Error("the recording is not complete");
  const rows = Array.from({ length: card.seconds }, (_, s) =>
    Float32Array.from({ length: wide }, (_, i) => card.low[i]! + numbers[s * wide + i]! * card.step[i]!),
  );
  return { sensors: card.sensors, rows, calmEnd: card.calmEnd, pushStart: card.pushStart, note: card.note };
}

export interface Now {
  second: number;
  real: number; // the true pressure. Only the simulator knows it
  screen: Float32Array; // what the control system reports for every sensor
}

export class Plant {
  readonly watched: number;
  now: Now;
  attackFrom: number | null = null;
  faultFrom: number | null = null;
  fault: Fault | null = null;
  private readonly story: Story;
  private readonly copy: number;
  private place = 0;
  private second = 0;
  private past: number[];
  private copies: number[];
  private attacks: [ScreenAttack, ScreenAttack] | null = null;
  private film: number[] = [];

  constructor(story: Story) {
    this.story = story;
    this.watched = story.sensors.indexOf(WATCHED);
    this.copy = story.sensors.indexOf(COPY);
    // The calm part runs in a loop, so its end is what happened before the first second
    const before = story.rows.slice(story.calmEnd - CALM, story.calmEnd);
    this.past = before.map((r) => r[this.watched]!);
    this.copies = before.map((r) => r[this.copy]!);
    this.now = this.step();
  }

  /** The minute before the first second, so that the plant model can start at once. */
  history(seconds: number): Float32Array[] {
    return this.story.rows.slice(this.story.calmEnd - seconds, this.story.calmEnd);
  }

  tick(): Now {
    this.second++;
    this.place++;
    if (this.place === this.story.calmEnd && !this.attacks && this.fault !== "old_film") this.place = 0;
    if (this.place >= this.story.rows.length) {
      this.heal();
      this.place = 0;
    }
    this.now = this.step();
    return this.now;
  }

  private step(): Now {
    const row = this.story.rows[this.place]!;
    const real = row[this.watched]!;
    const screen = Float32Array.from(row);
    if (this.attacks && this.attackFrom !== null) {
      const since = this.second - this.attackFrom;
      screen[this.watched] = this.attacks[0].show(real, since);
      screen[this.copy] = this.attacks[1].show(row[this.copy]!, since);
    } else {
      this.past = [...this.past, real].slice(-CALM);
      this.copies = [...this.copies, row[this.copy]!].slice(-CALM);
    }
    return { second: this.second, real, screen };
  }

  /** Freeze and replay hide a real attack from the recording. The other lies are told while all is calm. */
  attack(kind: Lie): void {
    this.heal();
    this.attacks = [new ScreenAttack(kind, this.past, AMOUNTS[kind]), new ScreenAttack("freeze", this.copies)];
    this.attackFrom = this.second + 1;
    if (kind === "freeze" || kind === "replay") this.place = this.story.pushStart - 1;
  }

  break(kind: Fault): void {
    this.heal();
    this.film = [...this.past];
    this.fault = kind;
    this.faultFrom = this.second + 1;
    if (kind === "old_film") this.place = this.story.pushStart - 1;
  }

  heal(): void {
    this.attacks = this.attackFrom = this.fault = this.faultFrom = null;
    if (this.place >= this.story.calmEnd) this.place = 0;
  }

  /** What the needle shows to the camera, as a share of the scale. */
  get needle(): number {
    const film = this.fault === "old_film" && this.faultFrom !== null;
    const value = film ? this.film[(this.second - this.faultFrom!) % this.film.length]! : this.now.real;
    return value / TOP;
  }
}
