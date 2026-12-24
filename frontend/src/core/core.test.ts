// The Python services and this website must give the same answers. `vectors.json` was written by the Python code.
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { learnFace, readDial, readingSpread, trusted, UnreadableDial, type Point } from "./geometry";
import { Judge } from "./judge";
import { fill, whatHappened, type Serious } from "./report";
import { ScreenAttack, type Lie } from "./tamper";
import vectors from "./vectors.json";
import { words, WordSearch } from "./words";

describe("geometry", () => {
  it.each(vectors.dials.map((d, i) => [i, d] as const))("dial %i reads the same as in Python", (_, dial) => {
    const points = dial.points as unknown as Point[];
    expect(readDial(points)).toBeCloseTo(dial.value, 9);
    expect(readingSpread(points, dial.spread)).toBeCloseTo(dial.sigma, 9);
  });

  it("refuses points that are not a dial", () => {
    const same = Array.from({ length: 7 }, (): Point => [0.5, 0.5]);
    expect(() => readDial(same)).toThrow(UnreadableDial);
    expect(trusted(same, Array(7).fill(0.01), 0.5)).toBeNull();
  });

  it("does not trust a reading when the second opinion is far away", () => {
    const { points, value } = vectors.dials[0]!;
    const sure = Array(7).fill(0.003) as number[];
    expect(trusted(points as unknown as Point[], sure, value)).not.toBeNull();
    expect(trusted(points as unknown as Point[], sure, value + 0.4)).toBeNull();
  });
});

describe("mounted camera", () => {
  const points = (p: unknown) => p as Point[];
  const face = learnFace(vectors.marked.installs.map(points));

  it("learns the same marks as in Python", () => {
    face.forEach((p, i) => p.forEach((v, k) => expect(v).toBeCloseTo(vectors.marked.face[i]![k]!, 9)));
  });

  it("believes and refuses the same pictures", () => {
    for (const look of vectors.marked.looks) {
      const read = trusted(points(look.points), look.spread, look.guess, face);
      if (look.read === null) expect(read).toBeNull();
      else {
        expect(read!.fraction).toBeCloseTo(look.read[0]!, 9);
        expect(read!.spread).toBeCloseTo(look.read[1]!, 9);
      }
    }
  });
});

describe("judge", () => {
  it.each(vectors.judged.map((r, i) => [i, r] as const))("run %i has the same verdict in every second", (_, run) => {
    const judge = new Judge({ gaugeError: run.gaugeError, offset: run.offset });
    for (const row of run.rows) {
      const [screen, camera, plant, same, verdict, difference, pressure, belief] = row as [
        number, number | null, number | null, number, string, number, number, number,
      ];
      const said = judge.look({
        screen, camera, cameraSigma: camera === null ? 0 : run.sigma, plant, plantSigma: run.plantSigma, samePicture: same === 1,
      });
      expect(said.verdict).toBe(verdict);
      expect(said.difference).toBeCloseTo(difference, 9);
      expect(said.pressure).toBeCloseTo(pressure, 9);
      expect(said.belief).toBeCloseTo(belief, 9);
    }
  });
});

describe("attacks", () => {
  it.each(vectors.lies.map((l) => [l.kind, l] as const))("%s shows the same numbers", (_, lie) => {
    const attack = new ScreenAttack(lie.kind as Lie, lie.past, lie.amount);
    lie.shown.forEach((value, i) => expect(attack.show(1.1 + 0.002 * i * 7, i * 7)).toBeCloseTo(value, 9));
  });
});

describe("report", () => {
  const facts = { tag: "P1_PIT01", unit: "bar", screen: 1.137, gauge: 1.552, plant: 1.5, started: "10:04:31" };

  it.each(vectors.reports.map((r) => [r.verdict, r.what] as const))("%s is described in the same words", (verdict, what) => {
    expect(whatHappened({ ...facts, verdict: verdict as Serious })).toBe(what);
  });

  it("puts this session's numbers into the prepared text", () => {
    const text = fill("Screen {screen}, gauge {gauge}, {difference} apart at {started}. {other}", { ...facts, verdict: "unclear" });
    expect(text).toBe("Screen 1.14, gauge 1.55, 0.41 apart at 10:04:31. {other}");
  });
});

describe("word search", () => {
  const passages = JSON.parse(readFileSync("../ai/advice/passages.json", "utf8")) as { id: number; title: string; text: string }[];
  const search = new WordSearch(passages.map((p) => `${p.title}. ${p.text}`));

  it.each(vectors.words.map((w) => [w.text, w] as const))("“%s” finds the same passages", (text, expected) => {
    expect(words(text)).toEqual(expected.words);
    expect(search.best(text, 5).map((i) => passages[i]!.id)).toEqual(expected.best);
  });
});
