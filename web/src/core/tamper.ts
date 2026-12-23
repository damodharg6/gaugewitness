// The attacks, as in `gaugewitness_plant/tamper.py`.

export type Lie = "freeze" | "replay" | "shift" | "drift" | "scale";
export type Fault = "old_film" | "still" | "covered";

export const CALM = 170;
const NEIGHBOURS = 5;

export class ScreenAttack {
  private readonly before: readonly number[];
  private readonly noise: readonly number[];
  private readonly kind: Lie;
  private readonly amount: number;

  constructor(kind: Lie, past: readonly number[], amount = 0) {
    if (past.length < 2) throw new Error("an attacker needs to see some values first");
    this.kind = kind;
    this.amount = amount;
    this.before = past.slice(-CALM);
    // How each value of the last minute differs from its neighbours. A slow climb is not noise
    const last = this.before.slice(-60);
    this.noise = last.map((value, i) => {
      const near = last.slice(Math.max(0, i - NEIGHBOURS), i + NEIGHBOURS + 1);
      return value - near.reduce((a, b) => a + b, 0) / near.length;
    });
  }

  /** What the screen shows `since` seconds after the attack began, while the real value is `real`. */
  show(real: number, since: number): number {
    switch (this.kind) {
      case "freeze":
        return this.before.at(-1)! + this.noise[since % this.noise.length]!;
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
