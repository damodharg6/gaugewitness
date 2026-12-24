// The control room without its looks: once a second it plays the plant, lets the network read the gauge,
// asks the plant model, and lets the judge decide. The page only shows `snapshot`.

import { learnFace, middle, trusted, type Face } from "../core/geometry";
import { isAlarm, Judge, type Settings, type Verdict } from "../core/judge";
import { firstBroken, following, type Entry } from "../core/ledger";
import type { Facts, Serious } from "../core/report";
import type { Fault, Lie } from "../core/tamper";
import type { GaugeReader, PlantModel, Seen } from "./networks";
import { Plant, TOP, WATCHED, type Story } from "./plant";

export const KEEP = 180; // seconds in the chart
// The reader's small error depends on where the needle stands, so the pictures come from five minutes
const INSTALL_SECONDS = 300;
const INSTALL_EVERY = 15;
const SMALLEST_ERROR = 0.02; // bar

/** Takes the picture that the camera sends now. Painted on a canvas on the page, made up in tests. */
export interface Camera {
  take(needle: number, how: { second: number; covered: boolean }): ImageData;
}

export interface Moment {
  second: number;
  screen: number;
  gauge: number | null;
  expected: number | null; // null while the plant model has no full minute yet
  sigma: number;
  verdict: Verdict;
}

export interface Incident {
  number: number;
  facts: Facts;
  after: number | null; // seconds between the attack and the alarm
  open: boolean;
}

export interface Snapshot {
  phase: "installing" | "running";
  moments: readonly Moment[];
  seen: Seen | null;
  level: number; // 0 calm, 1 alarm
  attack: Lie | null;
  fault: Fault | null;
  since: number | null; // seconds since the attack began
  incidents: readonly Incident[];
  log: readonly Entry[];
  broken: number | null;
  camera: string;
  offset: number;
  speed: number;
}

interface Parts {
  story: Story;
  reader: GaugeReader;
  model: PlantModel;
  camera: Camera;
  cameraName: string;
  clock?: () => Date;
}

const serious = (verdict: Verdict): verdict is Serious => verdict !== "agree" && verdict !== "watch";

function same(a: ImageData, b: ImageData | null): boolean {
  return b !== null && a.data.length === b.data.length && a.data.every((v, i) => v === b.data[i]);
}

export class Room {
  private readonly reader: GaugeReader;
  private readonly model: PlantModel;
  private readonly clock: () => Date;
  private camera: Camera;
  private plant: Plant;
  private judge: Judge;
  private settings: Settings = { gaugeError: SMALLEST_ERROR, offset: 0 };
  private face: Face | undefined;
  private past: Float32Array[];
  private last: ImageData | null = null;
  private listeners = new Set<() => void>();
  private timer: ReturnType<typeof setTimeout> | null = null;
  private turn = 0; // changes when the camera changes, so that an old loop stops
  private log: Entry[] = [];
  private attackKind: Lie | null = null;
  snapshot: Snapshot;

  constructor(parts: Parts) {
    this.reader = parts.reader;
    this.model = parts.model;
    this.camera = parts.camera;
    this.clock = parts.clock ?? (() => new Date());
    this.plant = new Plant(parts.story);
    this.judge = new Judge(this.settings);
    this.past = this.plant.history(parts.model.window);
    this.snapshot = {
      phase: "installing", moments: [], seen: null, level: 0, attack: null, fault: null, since: null, incidents: [],
      log: [], broken: null, camera: parts.cameraName, offset: 0, speed: 1,
    };
  }

  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  private set(change: Partial<Snapshot>): void {
    this.snapshot = { ...this.snapshot, ...change };
    for (const listener of this.listeners) listener();
  }

  /** What a technician does once: mark the scale, compare camera and screen while all is well, note the difference. */
  private async install(): Promise<void> {
    const rows = this.plant.history(INSTALL_SECONDS).filter((_, i) => i % INSTALL_EVERY === 0);
    const looks: { seen: Seen; real: number }[] = [];
    for (const [i, row] of rows.entries()) {
      const real = row[this.plant.watched]!;
      looks.push({ seen: await this.reader.see(this.camera.take(real / TOP, { second: -i - 1, covered: false })), real });
    }
    this.face = learnFace(looks.map((l) => l.seen.points));
    const off: number[] = [];
    for (const { seen, real } of looks) {
      const read = trusted(seen.points, seen.spread, seen.guess, this.face);
      if (read) off.push(read.fraction * TOP - real);
    }
    const offset = middle(off);
    this.settings = { offset, gaugeError: Math.max(SMALLEST_ERROR, 1.4826 * middle(off.map((v) => Math.abs(v - offset)))) };
  }

  async start(): Promise<void> {
    const turn = ++this.turn;
    await this.install();
    if (turn !== this.turn) return;
    this.judge = new Judge(this.settings);
    this.set({ phase: "running", offset: this.settings.offset });
    const loop = async () => {
      const began = performance.now();
      await this.second();
      if (turn !== this.turn) return;
      this.timer = setTimeout(loop, Math.max(0, 1000 / this.snapshot.speed - (performance.now() - began)));
    };
    void loop();
  }

  stop(): void {
    this.turn++;
    if (this.timer) clearTimeout(this.timer);
  }

  async use(camera: Camera, name: string): Promise<void> {
    this.stop();
    this.camera = camera;
    this.plant.heal();
    this.attackKind = null;
    this.last = null;
    this.set({ phase: "installing", camera: name, attack: null, fault: null, since: null, moments: [], level: 0 });
    await this.start();
  }

  /** One second of the plant. */
  async second(): Promise<void> {
    const now = this.plant.tick();
    const { fault } = this.plant;
    const still = fault === "still" && this.last;
    const picture = still || this.camera.take(this.plant.needle, { second: now.second, covered: fault === "covered" });
    const samePicture = same(picture, this.last);
    this.last = picture;
    this.past = [...this.past, now.screen].slice(-this.model.window);
    const seen = await this.reader.see(picture);
    const expected = await this.model.expect(this.past);
    const read = seen.clear ? trusted(seen.points, seen.spread, seen.guess, this.face) : null;
    const screen = now.screen[this.plant.watched]!;
    const opinion = this.judge.look({
      screen, camera: read && read.fraction * TOP, cameraSigma: read ? read.spread * TOP : 0,
      plant: expected.value, plantSigma: expected.sigma, samePicture,
    });
    const moment: Moment = {
      second: now.second, screen, gauge: read && read.fraction * TOP - this.settings.offset,
      expected: expected.value, sigma: expected.sigma, verdict: opinion.verdict,
    };
    const from = this.plant.attackFrom ?? this.plant.faultFrom;
    const change: Partial<Snapshot> = {
      moments: [...this.snapshot.moments, moment].slice(-KEEP), seen, level: opinion.pressure,
      attack: this.plant.attackFrom === null ? null : this.attackKind, fault,
      since: from === null ? null : Math.max(0, now.second - from),
    };
    if (opinion.changed) Object.assign(change, await this.changed(moment, from));
    this.set(change);
  }

  private async changed(moment: Moment, from: number | null): Promise<Partial<Snapshot>> {
    const { incidents } = this.snapshot;
    const current = incidents.find((i) => i.open);
    const time = this.clock().toLocaleTimeString("en-GB");
    if (serious(moment.verdict)) {
      const facts: Facts = current
        ? { ...current.facts, verdict: moment.verdict }
        : {
            tag: WATCHED, unit: "bar", verdict: moment.verdict, screen: moment.screen, gauge: moment.gauge ?? NaN,
            plant: moment.expected, started: time,
          };
      const incident: Incident = {
        number: current?.number ?? incidents.length + 1, facts, open: true,
        after: current?.after ?? (from === null ? null : moment.second - from),
      };
      await this.write({
        event: current ? "renamed" : "opened", incident: incident.number, verdict: moment.verdict, time,
        ...(current ? {} : { screen: round(moment.screen), gauge: round(moment.gauge), expected: round(moment.expected) }),
      });
      return { incidents: [incident, ...incidents.filter((i) => i !== current)], log: this.log };
    }
    if (!current || isAlarm(moment.verdict)) return {};
    await this.write({ event: "closed", incident: current.number, time });
    return { incidents: incidents.map((i) => (i === current ? { ...i, open: false } : i)), log: this.log };
  }

  private async write(body: Record<string, unknown>): Promise<void> {
    this.log = [...this.log, await following(this.log.at(-1), body)];
  }

  attack(kind: Lie): void {
    this.plant.attack(kind);
    this.attackKind = kind;
    this.set({ attack: kind, fault: null, since: 0 });
  }

  break(kind: Fault): void {
    this.plant.break(kind);
    this.set({ attack: null, fault: kind, since: 0 });
  }

  heal(): void {
    this.plant.heal();
    this.set({ attack: null, fault: null, since: null });
  }

  setSpeed(speed: number): void {
    this.set({ speed });
  }

  /** What an intruder would do next: change the log so that the alarm looks harmless. */
  async forge(): Promise<void> {
    const at = this.log.findIndex((e) => e.body["event"] === "opened");
    if (at < 0) return;
    const body = { ...this.log[at]!.body, gauge: this.log[at]!.body["screen"] };
    this.log = this.log.map((e, i) => (i === at ? { ...e, body } : e));
    this.set({ log: this.log, broken: await firstBroken(this.log) });
  }
}

const round = (value: number | null) => (value === null ? null : Number(value.toFixed(3)));
