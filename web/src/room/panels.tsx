import { useEffect, useRef, useState, type ReactNode } from "react";
import type { Verdict } from "../core/judge";
import type { Fault, Lie } from "../core/tamper";
import type { Seen } from "./networks";
import type { Room, Snapshot } from "./room";

export const HEADLINES: Record<Verdict, string> = {
  agree: "The screen and the gauge agree.",
  watch: "They differ a little. Watching.",
  screen_false: "The control screen is wrong. Trust the gauge.",
  camera_wrong: "The camera is wrong. Go and look at the gauge.",
  unclear: "The screen and the gauge disagree.",
  blind: "The camera cannot see the gauge.",
};

const LIES: Record<Lie, [name: string, what: string]> = {
  freeze: ["Freeze it", "The number stops. Behind it, the pressure climbs as in the real attack of 12 August 2022."],
  replay: ["Play old values", "The last calm minutes are shown again while the pressure climbs."],
  shift: ["Show 0.3 bar less", "The number still moves, but it is always too low."],
  drift: ["Drift away slowly", "The number leaves the truth by 0.1 bar a minute."],
  scale: ["Show only 80 %", "Every value is a fifth too small."],
};

const FAULTS: Record<Fault, [name: string, what: string]> = {
  old_film: ["Show it an old film", "The camera sees yesterday's needle while the real pressure climbs."],
  still: ["Freeze its picture", "The same picture arrives again and again."],
  covered: ["Cover the lens", "Something hangs in front of the camera."],
};

export function Plate({ snapshot }: { snapshot: Snapshot }) {
  const verdict = snapshot.moments.at(-1)?.verdict ?? "agree";
  const alarm = verdict !== "agree" && verdict !== "watch";
  const incident = snapshot.incidents.find((i) => i.open);
  const installing = snapshot.phase === "installing";
  let detail = "Three witnesses check the pressure every second: the screen, the camera and the other sensors.";
  if (installing) detail = "Comparing camera and screen once, as a technician does after mounting a camera.";
  else if (incident && incident.after !== null) detail = `Alarm ${incident.after} seconds after the attack began.`;
  else if (snapshot.since !== null) detail = `The attack has been running for ${snapshot.since} seconds.`;
  return (
    <div
      role="status"
      className={`rounded-md px-5 py-4 transition-colors duration-300 ${alarm ? "bg-signal text-white" : "bg-enamel"}`}
    >
      <h1 className="text-2xl sm:text-4xl">{installing ? "Getting ready." : HEADLINES[verdict]}</h1>
      <p className={`mt-1 ${alarm ? "" : "text-moss"}`}>{detail}</p>
    </div>
  );
}

const NAMES = ["centre", "tip", "0", "", "", "", "end"];

/** The seven points that the network marked. A person can check them at a glance. */
export function Marks({ seen, className = "" }: { seen: Seen; className?: string }) {
  const [pivot, tip, ...scale] = seen.points.map(([x, y]) => [x * 100, y * 100] as const);
  return (
    <svg viewBox="0 0 100 100" className={`pointer-events-none absolute inset-0 size-full ${className}`} aria-hidden="true">
      <polyline points={scale.map((p) => p.join(",")).join(" ")} fill="none" stroke="#2457a6" strokeWidth="0.5" strokeDasharray="1.5 1.2" />
      <line x1={pivot![0]} y1={pivot![1]} x2={tip![0]} y2={tip![1]} stroke="#2457a6" strokeWidth="0.7" />
      {[pivot!, tip!, ...scale].map(([x, y], i) => (
        <circle key={NAMES[i]! + i} cx={x} cy={y} r={i < 2 ? 1.9 : 1.5} fill="#ffffff" stroke="#2457a6" strokeWidth="0.8" />
      ))}
    </svg>
  );
}

export function CameraPanel({ snapshot, canvas, views = [], onView }: {
  snapshot: Snapshot;
  canvas: HTMLCanvasElement | null;
  views?: readonly { id: string; name: string }[];
  onView?: (id: string) => void;
}) {
  const shown = useRef<HTMLCanvasElement>(null);
  const [marks, setMarks] = useState(true);
  const last = snapshot.moments.at(-1);
  useEffect(() => {
    const ctx = shown.current?.getContext("2d");
    if (ctx && canvas) ctx.drawImage(canvas, 0, 0, 560, 560);
  });
  return (
    <section className="panel" aria-labelledby="camera-title">
      <h2 id="camera-title" className="text-lg">What the camera sees</h2>
      <div className="relative mt-3 overflow-hidden rounded-md">
        <canvas ref={shown} width={560} height={560} className="block w-full" aria-label="Camera picture of the pressure gauge" role="img" />
        {marks && snapshot.seen && last && last.gauge !== null && <Marks seen={snapshot.seen} />}
      </div>
      <p className="mt-3 flex items-baseline justify-between gap-3">
        <span className="text-moss">The network reads</span>
        <Number value={last?.gauge ?? null} colour="text-gauge" />
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2">
        <label className="flex items-center gap-2">
          <input type="checkbox" className="size-5 accent-screen" checked={marks} onChange={(e) => setMarks(e.target.checked)} />
          Show what it marks
        </label>
        {onView && (
          <label className="flex min-w-0 flex-1 items-center gap-2">
            <span className="sr-only">Gauge</span>
            <select className="field w-full" value={snapshot.camera} onChange={(e) => onView(e.target.value)}>
              {views.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}
            </select>
          </label>
        )}
      </div>
    </section>
  );
}

function Number({ value, colour }: { value: number | null; colour: string }) {
  return (
    <span className={`text-2xl font-bold tabular-nums ${colour}`}>
      {value === null ? "not readable" : `${value.toFixed(2)} bar`}
    </span>
  );
}

export function ScreenPanel({ snapshot }: { snapshot: Snapshot }) {
  const last = snapshot.moments.at(-1);
  const recent = snapshot.moments.slice(-60);
  const low = Math.min(...recent.map((m) => m.screen)) - 0.03;
  const high = Math.max(...recent.map((m) => m.screen)) + 0.03;
  const line = recent.map((m, i) => `${(i / 59) * 100},${40 - ((m.screen - low) / (high - low)) * 40}`).join(" ");
  return (
    <section className="flex flex-col rounded-md bg-bottle p-4 text-glow sm:p-5" aria-labelledby="screen-title">
      <h2 id="screen-title" className="text-lg text-white">What the control screen shows</h2>
      <p className="mt-6">Heat exchanger, outlet pressure</p>
      <p className="text-6xl font-bold tabular-nums text-white sm:text-7xl">
        {last ? last.screen.toFixed(2) : "–"} <span className="text-2xl font-normal text-glow">bar</span>
      </p>
      <svg viewBox="0 0 100 40" preserveAspectRatio="none" className="mt-6 h-28 w-full" aria-hidden="true">
        <polyline points={line} fill="none" stroke="#bfe8cf" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
      </svg>
      <p className="text-sm">The last minute, tag P1_PIT01</p>
      <p className="mt-auto pt-6">{snapshot.attack ? "Everything looks normal here. That is the problem." : "Everything looks normal here."}</p>
    </section>
  );
}

export function Attacks({ room, snapshot }: { room: Room; snapshot: Snapshot }) {
  const [lie, setLie] = useState<Lie>("freeze");
  const running = snapshot.attack !== null || snapshot.fault !== null;
  const ready = snapshot.phase === "running";
  const [, what] = snapshot.fault ? FAULTS[snapshot.fault] : LIES[snapshot.attack ?? lie];
  return (
    <section className="flex flex-col gap-4 rounded-md bg-foam-deep p-4 sm:p-5" aria-labelledby="attack-title">
      <h2 id="attack-title" className="text-lg">You are the attacker</h2>
      <div className="flex items-center gap-5">
        <div className="mushroom shrink-0">
          <button type="button" disabled={!ready} aria-pressed={running} aria-labelledby="mushroom-label"
            onClick={() => (running ? room.heal() : room.attack(lie))} />
        </div>
        <p id="mushroom-label" className="text-xl font-bold leading-tight">{running ? "Stop the attack" : "Hack the screen"}</p>
      </div>
      <label className="block">
        <span className="mb-1 block text-sm text-moss">What the screen should do</span>
        <select className="field w-full" value={lie} disabled={running || !ready} onChange={(e) => setLie(e.target.value as Lie)}>
          {Object.entries(LIES).map(([id, [name]]) => <option key={id} value={id}>{name}</option>)}
        </select>
      </label>
      <p className="min-h-[4.5em] text-sm">{what}</p>
      <div>
        <h3 className="text-base">Or fool the camera</h3>
        <div className="mt-2 flex flex-wrap gap-2">
          {Object.entries(FAULTS).map(([id, [name]]) => (
            <button key={id} type="button" className="button-quiet text-sm" disabled={running || !ready} onClick={() => room.break(id as Fault)}>
              {name}
            </button>
          ))}
        </div>
      </div>
      <Choice label="Speed" value={snapshot.speed} options={[[1, "Real time"], [3, "3 times faster"]]} onChange={(v) => room.setSpeed(v)} />
    </section>
  );
}

function Choice<T extends number>({ label, value, options, onChange }: {
  label: string; value: T; options: readonly (readonly [T, ReactNode])[]; onChange: (value: T) => void;
}) {
  return (
    <fieldset className="mt-auto flex flex-wrap items-center gap-x-4 gap-y-1">
      <legend className="sr-only">{label}</legend>
      {options.map(([id, name]) => (
        <label key={id} className="flex min-h-8 items-center gap-2">
          <input type="radio" className="size-5 accent-bottle" checked={value === id} onChange={() => onChange(id)} />
          {name}
        </label>
      ))}
    </fieldset>
  );
}
