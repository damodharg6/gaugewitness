// The attacks, as in `gaugewitness_plant/tamper.py`.

export type Lie = "freeze" | "replay" | "shift" | "drift" | "scale";
export type Fault = "old_film" | "still" | "covered";

export const CALM = 170;

export class ScreenAttack {
  private readonly before: readonly number[];
  private readonly kind: Lie;
  private readonly amount: number;

  constructor(kind: Lie, past: readonly number[], amount = 0) {
    if (past.length < 2) throw new Error("an attacker needs to see some values first");
    this.kind = kind;
    this.amount = amount;
    this.before = past.slice(-CALM);
  }

  /** What the screen shows `since` seconds after the attack began, while the real value is `real`. */
  show(real: number, since: number): number {
    switch (this.kind) {
      case "freeze": {
        const noise = this.before.slice(-60);
        const mean = noise.reduce((a, b) => a + b, 0) / noise.length;
        return this.before.at(-1)! + noise[since % noise.length]! - mean;
      }
      case "replay":
        return this.before[since % this.before.length]!;
      case "shift":
        return real + this.amount;
      case "drift":
        return real + (this.amount * since) / 60;
      case "scale":
        return real * this.amount;
    }
  }
}
