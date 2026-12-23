// The report after an alarm. The language model's text was written and checked beforehand, once for each kind
// of alarm; the measured numbers of this session are put into it here.

import type { Verdict } from "./judge";

export type Serious = Exclude<Verdict, "agree" | "watch">;

export interface Facts {
  tag: string;
  unit: string;
  verdict: Serious;
  screen: number;
  gauge: number;
  plant: number | null;
  started: string;
}

export interface Source {
  source: string;
  title: string;
  url: string;
  text: string;
}

export interface Prepared {
  headline: string;
  /** Has {screen}, {gauge}, {difference}, {plant} and {started} where the numbers go. */
  what: string;
  steps: { text: string; source: number }[];
  sources: Source[];
  written_by: string;
}

export function whatHappened(facts: Facts): string {
  const a = `${facts.screen.toFixed(2)} ${facts.unit}`;
  const b = `${facts.gauge.toFixed(2)} ${facts.unit}`;
  if (facts.verdict === "blind")
    return `At ${facts.started} the camera had delivered no readable picture for half a minute. The control screen showed ${a} for ${facts.tag}, and nothing checks this value now.`;
  const text = `At ${facts.started} the control screen showed ${a} for ${facts.tag}, but the needle stood at ${b}.`;
  if (facts.plant === null) return text;
  const side =
    facts.verdict === "screen_false"
      ? "This fits the gauge better than the screen."
      : facts.verdict === "camera_wrong"
        ? "This fits the screen better than the gauge."
        : "This does not clearly fit either of them.";
  return `${text} The other sensors suggest about ${facts.plant.toFixed(2)} ${facts.unit}. ${side}`;
}

/** Puts the numbers of this session into the prepared text. */
export function fill(text: string, facts: Facts): string {
  const values: Record<string, string> = {
    screen: facts.screen.toFixed(2),
    gauge: facts.gauge.toFixed(2),
    // From the rounded values, so that everybody who checks the subtraction gets the same
    difference: Math.abs(Number(facts.gauge.toFixed(2)) - Number(facts.screen.toFixed(2))).toFixed(2),
    plant: facts.plant === null ? "an unknown value" : facts.plant.toFixed(2),
    started: facts.started,
  };
  return text.replace(/\{(\w+)\}/g, (whole, key: string) => values[key] ?? whole);
}
