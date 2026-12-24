// The control room of a running installation. It shows what the `desk` service says and decides nothing itself.

import type { Point } from "../core/geometry";
import type { Verdict } from "../core/judge";
import type { Entry } from "../core/ledger";
import type { Prepared, Serious } from "../core/report";
import { KEEP, type Incident, type Moment, type Snapshot } from "./room";

export interface Site {
  name: string;
  tag: string;
  unit: string;
}

interface Finding {
  second: number;
  verdict: Verdict;
  screen: number;
  camera: number | null;
  plant: number | null;
  plant_sigma: number | null;
  pressure: number;
  points?: Point[];
}

interface Case {
  number: number;
  started: string;
  ended: string | null;
  verdict: Serious;
  screen: number;
  gauge: number | null;
  expected: number | null;
}

export interface LiveState {
  snapshot: Snapshot;
  site: Site | null;
  report: Prepared | undefined;
  connected: boolean;
}

export const momentOf = (f: Finding): Moment => ({
  second: f.second,
  screen: f.screen,
  gauge: f.camera,
  expected: f.plant,
  sigma: f.plant_sigma ?? 0,
  verdict: f.verdict,
});

const incidentOf = (c: Case, site: Site): Incident => ({
  number: c.number,
  facts: {
    tag: site.tag, unit: site.unit, verdict: c.verdict, screen: c.screen, gauge: c.gauge ?? NaN, plant: c.expected, started: c.started,
  },
  after: null,
  open: c.ended === null,
});

async function get<T>(path: string): Promise<T> {
  const answer = await fetch(`/api/${path}`);
  if (!answer.ok) throw new Error(`${path}: ${answer.status}`);
  return answer.json() as Promise<T>;
}

export class LiveRoom {
  readonly canvas = document.createElement("canvas");
  private listeners = new Set<() => void>();
  private stream: EventSource | null = null;
  state: LiveState = {
    connected: false, site: null, report: undefined,
    snapshot: {
      phase: "running", moments: [], seen: null, level: 0, attack: null, fault: null, since: null, incidents: [], log: [],
      broken: null, camera: "", offset: 0, speed: 1,
    },
  };

  constructor() {
    this.canvas.width = this.canvas.height = 560;
  }

  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  private set(change: Partial<LiveState>, inside: Partial<Snapshot> = {}): void {
    this.state = { ...this.state, ...change, snapshot: { ...this.state.snapshot, ...inside } };
    for (const listener of this.listeners) listener();
  }

  start(): void {
    this.stream = new EventSource("/api/live");
    // Also after a lost connection: the history fills the gap
    this.stream.onopen = () => void this.fill();
    this.stream.onerror = () => this.set({ connected: false });
    this.stream.addEventListener("finding", (e) => void this.finding(JSON.parse(e.data as string) as Finding));
    for (const kind of ["incident", "report", "answered"]) this.stream.addEventListener(kind, () => void this.incidents());
  }

  stop(): void {
    this.stream?.close();
  }

  private async fill(): Promise<void> {
    try {
      const [site, history] = await Promise.all([get<Site>("site"), get<Finding[]>(`history?seconds=${KEEP}`)]);
      this.set({ site, connected: true }, { moments: history.map(momentOf) });
      await this.incidents();
    } catch {
      this.set({ connected: false });
    }
  }

  private async incidents(): Promise<void> {
    const { site } = this.state;
    if (!site) return;
    const [cases, log, check] = await Promise.all([
      get<Case[]>("incidents"), get<Entry[]>("ledger?count=6"), get<{ first_broken: number | null }>("ledger/check"),
    ]);
    const report = cases[0] && (await get<Prepared>(`incidents/${cases[0].number}/report`).catch(() => undefined));
    this.set({ report }, { incidents: cases.map((c) => incidentOf(c, site)), log: log.toReversed(), broken: check.first_broken });
  }

  private async finding(f: Finding): Promise<void> {
    const answer = await fetch("/api/picture");
    if (answer.ok) {
      const picture = await createImageBitmap(await answer.blob());
      this.canvas.getContext("2d")!.drawImage(picture, 0, 0, 560, 560);
    }
    const seen = f.points?.length === 7 ? { points: f.points, spread: [], guess: 0, clear: true, milliseconds: 0 } : null;
    this.set({ connected: true }, { moments: [...this.state.snapshot.moments, momentOf(f)].slice(-KEEP), seen, level: f.pressure });
  }
}
