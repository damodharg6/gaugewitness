import { describe, expect, it } from "vitest";
import type { Point } from "../core/geometry";
import { firstBroken, following, type Entry } from "../core/ledger";
import { contrast, LEAST_CONTRAST, type GaugeReader, type PlantModel } from "./networks";
import { openStory, Plant, TOP, WATCHED, type Story } from "./plant";
import { Room, type Camera } from "./room";

const SENSORS = [WATCHED, "P4_ST_PT01"];

/** Calm at 1.1 bar for 300 seconds, then a push up to 1.6 bar. */
function story(): Story {
  const rows = Array.from({ length: 600 }, (_, s) => {
    const push = Math.min(1, Math.max(0, (s - 300) / 60));
    return Float32Array.of(1.1 + 0.005 * Math.sin(s / 5) + 0.5 * push, 9900 + 100 * push);
  });
  return { sensors: SENSORS, rows, calmEnd: 300, pushStart: 300, note: "made for tests" };
}

/** A picture whose first dots say where the needle is. */
const camera: Camera = {
  take(needle, { second, covered }) {
    const data = new Uint8ClampedArray(16);
    const value = Math.round(needle * 60_000);
    data.set([value >> 8, value & 255, second & 255, covered ? 1 : 0]);
    return { data, width: 2, height: 2, colorSpace: "srgb" } as ImageData;
  },
};

function dial(fraction: number): Point[] {
  const at = (share: number): Point => {
    const a = ((135 + 270 * share) * Math.PI) / 180;
    return [0.5 + 0.3 * Math.cos(a), 0.5 + 0.3 * Math.sin(a)];
  };
  return [[0.5, 0.5], at(fraction), ...[0, 0.25, 0.5, 0.75, 1].map(at)];
}

const reader: GaugeReader = {
  async see({ data }) {
    const fraction = (data[0]! * 256 + data[1]!) / 60_000;
    return { points: dial(fraction), spread: Array(7).fill(0.003), guess: fraction, clear: !data[3], milliseconds: 1 };
  },
};

/** Knows the pressure from the other sensors. */
const model = (value: () => number): PlantModel => ({ window: 60, expect: async () => ({ value: value(), sigma: 0.05 }) });

async function run(room: Room, seconds: number): Promise<string[]> {
  const verdicts = [];
  for (let i = 0; i < seconds; i++) {
    await room.second();
    verdicts.push(room.snapshot.moments.at(-1)!.verdict);
  }
  return verdicts;
}

const make = (value: () => number = () => 1.1) =>
  new Room({ story: story(), reader, model: model(value), camera, cameraName: "clean", clock: () => new Date(2026, 0, 1, 10, 4, 31) });

describe("control room", () => {
  it("stays calm as long as nobody attacks", async () => {
    expect(new Set(await run(make(), 400))).toEqual(new Set(["agree"]));
  });

  it("finds a frozen screen, names it and writes it down", async () => {
    const room: Room = make(() => room["plant"].now.real);
    await run(room, 30);
    room.attack("freeze");
    const verdicts = await run(room, 60);
    expect(verdicts.at(-1)).toBe("screen_false");
    const [incident] = room.snapshot.incidents;
    expect(incident!.after).toBeGreaterThan(0);
    expect(incident!.after).toBeLessThan(30);
    expect(incident!.facts.started).toBe("10:04:31");
    expect(incident!.facts.gauge).toBeGreaterThan(incident!.facts.screen);
    expect(room.snapshot.log[0]!.body["event"]).toBe("opened");
  });

  it("says so if the camera is shown an old film", async () => {
    const room: Room = make(() => room["plant"].now.real);
    await run(room, 30);
    room.break("old_film");
    expect((await run(room, 90)).at(-1)).toBe("camera_wrong");
  });

  it.each(["still", "covered"] as const)("goes blind, not silent, when the camera is %s", async (fault) => {
    const room = make();
    await run(room, 5);
    room.break(fault);
    expect((await run(room, 32)).at(-1)).toBe("blind");
  });

  it("compares camera and screen over five minutes, not only where the needle stands now", async () => {
    const calm = story();
    const rows = calm.rows.map((row, s) => (s < 300 ? Float32Array.of(s < 180 ? 1.27 : 1.2, row[1]!) : row));
    const uneven: GaugeReader = {
      async see(picture) {
        const seen = await reader.see(picture);
        return { ...seen, points: dial(seen.guess + (seen.guess * TOP < 1.23 ? -0.014 : 0.015) / TOP) };
      },
    };
    const room = new Room({ story: { ...calm, rows }, reader: uneven, model: model(() => 1.2), camera, cameraName: "clean" });
    await room.start();
    room.stop();
    expect(room.snapshot.offset).toBeCloseTo(0.015, 3); // the last two minutes alone would say -0.014
  });

  it("closes the alarm after the attack and keeps the log whole", async () => {
    const room = make();
    await run(room, 10);
    room.attack("shift");
    await run(room, 40);
    room.heal();
    expect((await run(room, 40)).at(-1)).toBe("agree");
    expect(room.snapshot.incidents[0]!.open).toBe(false);
    expect(await firstBroken(room.snapshot.log)).toBeNull();
    await room.forge();
    expect(room.snapshot.broken).toBe(1);
  });
});

describe("plant", () => {
  it("changes the screen and its copy, never the needle", () => {
    const plant = new Plant(story());
    plant.attack("freeze");
    for (let i = 0; i < 80; i++) plant.tick();
    expect(plant.needle * TOP).toBeGreaterThan(1.55);
    expect(plant.now.screen[0]).toBeLessThan(1.12);
    expect(plant.now.screen[1]).toBeCloseTo(9900, 0);
  });

  it("opens the packed recording", () => {
    const card = { sensors: SENSORS, seconds: 2, low: [1, 0], step: [0.001, 1], calmEnd: 1, pushStart: 1, note: "" };
    const { rows } = openStory(card, Uint16Array.of(100, 7, 200, 9).buffer);
    expect(rows[1]![0]).toBeCloseTo(1.2, 5);
    expect(rows[1]![1]).toBe(9);
    expect(() => openStory(card, Uint16Array.of(1, 2).buffer)).toThrow("not complete");
  });
});

describe("log", () => {
  it("finds a removed entry", async () => {
    const log: Entry[] = [];
    for (let i = 0; i < 5; i++) log.push(await following(log.at(-1), { i }));
    expect(await firstBroken(log)).toBeNull();
    expect(await firstBroken(log.filter((_, i) => i !== 2))).toBe(3);
  });
});

it("sees no contrast in the picture of a covered lens", () => {
  const picture = (value: (i: number) => number) => ({ data: Uint8ClampedArray.from({ length: 4000 }, (_, i) => value(i >> 2)) });
  expect(contrast(picture((i) => 28 + (i % 8)))).toBeLessThan(LEAST_CONTRAST);
  expect(contrast(picture((i) => (i % 4 ? 200 : 60)))).toBe(140);
});
