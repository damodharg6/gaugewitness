// Decides, second by second, whether the control screen, the camera or nobody is wrong.
// The same rules as `domain/judge.py`; `core.test.ts` checks both against shared values.

export type Verdict = "agree" | "watch" | "screen_false" | "camera_wrong" | "unclear" | "blind";

export interface Settings {
  gaugeError: number;
  offset: number;
}

export interface Look {
  screen: number;
  camera: number | null;
  cameraSigma: number;
  plant: number | null;
  plantSigma: number;
  samePicture: boolean;
}

export interface Opinion {
  verdict: Verdict;
  difference: number;
  pressure: number;
  belief: number;
  changed: boolean;
}

const DELAY = 3;
const SLACK = 1;
const LIMIT = 12;
const LARGEST_STEP = 4;
const CLEAR = 20;
const BLIND = 30;
const PLANT_ERROR = 0.03;
const BELIEF_LIMIT = 16;
const BELIEF_MEMORY = 0.95;
const FITS = 1; // doubts

const ALARMS: ReadonlySet<Verdict> = new Set(["screen_false", "camera_wrong", "unclear"]);
export const isAlarm = (verdict: Verdict) => ALARMS.has(verdict);

export class Judge {
  private screens: number[] = [];
  private sum = 0;
  private belief = 0;
  private calm = 0;
  private unread = 0;
  private verdict: Verdict = "agree";
  private readonly set: Settings;

  constructor(settings: Settings) {
    this.set = settings;
  }

  look(now: Look): Opinion {
    this.screens = [...this.screens, now.screen].slice(-(DELAY + 1));
    const before = this.verdict;
    if (now.camera === null || now.samePicture) {
      this.unread++;
      if (this.unread >= BLIND && !isAlarm(this.verdict)) this.verdict = "blind";
      return this.opinion(0, before);
    }
    this.unread = 0;
    const needle = now.camera - this.set.offset;
    const difference = this.beyondDelay(needle);
    const sigmas = Math.abs(difference) / Math.hypot(now.cameraSigma, this.set.gaugeError);
    this.sum = Math.min(Math.max(0, this.sum + Math.min(sigmas - SLACK, LARGEST_STEP)), 2 * LIMIT);
    this.askPlant(now, needle);
    this.verdict = this.decide(sigmas);
    return this.opinion(difference, before);
  }

  /** The needle may match any screen value of the last few seconds; the camera is a little late. */
  private beyondDelay(needle: number): number {
    const low = Math.min(...this.screens);
    const high = Math.max(...this.screens);
    return needle > high ? needle - high : needle < low ? needle - low : 0;
  }

  private askPlant(now: Look, needle: number): void {
    if (now.plant === null) {
      this.belief *= BELIEF_MEMORY;
      return;
    }
    const toScreen = Math.abs(now.plant - now.screen);
    const toNeedle = Math.abs(now.plant - needle);
    const doubt = Math.max(now.plantSigma, PLANT_ERROR);
    // A witness who fits neither side supports nobody, even if one side is a little nearer
    const favour = Math.min(toScreen, toNeedle) <= FITS * doubt ? (toScreen - toNeedle) / doubt : 0;
    this.belief = this.belief * BELIEF_MEMORY + Math.max(-1.5, Math.min(1.5, favour));
  }

  private decide(sigmas: number): Verdict {
    if (isAlarm(this.verdict)) {
      this.calm = sigmas <= SLACK ? this.calm + 1 : 0;
      if (this.calm >= CLEAR) {
        this.sum = this.belief = this.calm = 0;
        return "agree";
      }
    } else if (this.sum < LIMIT) {
      return this.sum > LIMIT / 3 ? "watch" : "agree";
    } else {
      this.calm = 0;
    }
    if (this.belief >= BELIEF_LIMIT) return "screen_false";
    if (this.belief <= -BELIEF_LIMIT) return "camera_wrong";
    // An alarm that already named one side keeps the name; later doubt does not take it back
    return this.verdict === "screen_false" || this.verdict === "camera_wrong" ? this.verdict : "unclear";
  }

  private opinion(difference: number, before: Verdict): Opinion {
    return {
      verdict: this.verdict,
      difference,
      pressure: Math.min(1, this.sum / LIMIT),
      belief: this.belief,
      changed: this.verdict !== before,
    };
  }
}
