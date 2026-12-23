import { useEffect, useRef, type ReactNode } from "react";
import type { Verdict } from "../core/judge";
import type { Seen } from "./networks";
import type { Snapshot } from "./room";

export const HEADLINES: Record<Verdict, string> = {
  agree: "The screen and the gauge agree.",
  watch: "They differ a little. Watching.",
  screen_false: "The control screen is wrong. Trust the gauge.",
  camera_wrong: "The camera is wrong. Go and look at the gauge.",
  unclear: "The screen and the gauge disagree.",
  blind: "The camera cannot see the gauge.",
};

const TILES: readonly [Verdict, string, string][] = [
  ["agree", "All agree", "tile-calm"],
  ["watch", "Small difference", "tile-warn"],
  ["blind", "Camera is blind", "tile-warn"],
  ["screen_false", "Screen is wrong", "tile-alarm"],
  ["camera_wrong", "Camera is wrong", "tile-alarm"],
  ["unclear", "No clear answer", "tile-alarm"],
];

/** The board with one lamp for each opinion of the judge, as it hangs in real control rooms. */
export function Board({ snapshot, name, children }: { snapshot: Snapshot; name: ReactNode; children?: ReactNode }) {
  const verdict = snapshot.moments.at(-1)?.verdict ?? "agree";
  const incident = snapshot.incidents.find((i) => i.open);
  const installing = snapshot.phase === "installing";
  let detail: ReactNode = "Three witnesses check the pressure every second: the screen, the camera and the other sensors.";
  if (installing) detail = "Comparing camera and screen once, as a technician does after mounting a camera.";
  else if (incident)
    detail = (
      <>
        {incident.after !== null && `Alarm ${incident.after} seconds after the attack began. `}
        <a href="#report">Read the report</a>
      </>
    );
  else if (snapshot.since !== null) detail = `The attack has been running for ${snapshot.since} seconds.`;
  return (
    <header className="board">
      <div>
        <p className="flex flex-wrap gap-x-5">{name}</p>
        <div role="status" className="mt-1 min-h-25 lg:min-h-20">
          <h1 className="text-2xl lg:text-3xl">{installing ? "Getting ready." : HEADLINES[verdict]}</h1>
          <p className="mt-1">{detail}</p>
        </div>
        {children}
      </div>
      <ul className="tiles" aria-hidden="true">
        {TILES.map(([id, text, lit]) => <li key={id} className={!installing && verdict === id ? lit : ""}>{text}</li>)}
      </ul>
    </header>
  );
}

const PARTS = ["centre", "tip", "0", "quarter", "half", "three quarters", "end"];

/** The seven points that the network marked. A person can check them at a glance. */
export function Marks({ seen }: { seen: Seen }) {
  const [pivot, tip, ...scale] = seen.points.map(([x, y]) => [x * 100, y * 100] as const);
  return (
    <svg viewBox="0 0 100 100" className="pointer-events-none absolute inset-0 size-full" aria-hidden="true">
      <line x1={pivot![0]} y1={pivot![1]} x2={tip![0]} y2={tip![1]} stroke="#2457a6" strokeWidth="0.7" />
      {[pivot!, tip!, ...scale].map(([x, y], i) => (
        <circle key={PARTS[i]} cx={x} cy={y} r={i < 2 ? 1.9 : 1.5} fill="#ffffff" stroke="#2457a6" strokeWidth="0.8" />
      ))}
    </svg>
  );
}

const bar = (value: number | null | undefined) => (value == null ? null : value.toFixed(2));

/** The gauge on the pipe, as the camera sees it. */
export function GaugeOnPipe({ snapshot, canvas }: { snapshot: Snapshot; canvas: HTMLCanvasElement | null }) {
  const shown = useRef<HTMLCanvasElement>(null);
  const last = snapshot.moments.at(-1);
  useEffect(() => {
    const ctx = shown.current?.getContext("2d");
    if (ctx && canvas) ctx.drawImage(canvas, 0, 0, 560, 560);
  });
  return (
    <section className="station" aria-labelledby="camera-title">
      <h2 id="camera-title" className="nameplate">The gauge, by camera</h2>
      <div className="bezel">
        <canvas ref={shown} width={560} height={560} className="block size-full" aria-label="Camera picture of the pressure gauge" role="img" />
        {snapshot.seen && last && last.gauge !== null && <Marks seen={snapshot.seen} />}
      </div>
      <p className="reading">
        {last && last.gauge === null ? "not readable" : <>{bar(last?.gauge) ?? "–"} bar</>}
        <span className="block text-sm font-normal">read by the vision transformer</span>
      </p>
    </section>
  );
}

/** The picture of the plant that operators have in front of them all day. Only the pressure is a live value here. */
export function PlantScreen({ snapshot, place = "Heat exchanger", tag = "P1_PIT01" }: { snapshot: Snapshot; place?: string; tag?: string }) {
  const last = snapshot.moments.at(-1);
  const value = bar(last?.screen) ?? "–";
  return (
    <section className="station" aria-labelledby="screen-title">
      <h2 id="screen-title" className="nameplate">The control screen</h2>
      <div className="terminal">
        <div className="text-center text-glow sm:hidden" aria-hidden="true">
          <p className="text-sm">{place}</p>
          <p className="my-1 text-4xl font-bold leading-tight text-white">{value}</p>
          <p className="text-sm">bar, normal</p>
        </div>
        <svg viewBox="0 0 400 290" className="hidden size-full sm:block" role="img" aria-label={`Control screen: ${place}, ${tag}, ${value} bar, normal`}>
          <g fill="none" stroke="#7fae93" strokeWidth="3">
            <path d="M22 78h46v92H22z" />
            <path d="M23 112q11-6 22 0t22 0" strokeWidth="2" />
            <path d="M68 150h42M150 150h48M300 150h84" />
            <circle cx="130" cy="150" r="20" />
            <path d="M121 137l22 13-22 13z" fill="#7fae93" stroke="none" />
            <path d="M198 112h102v76H198z" />
            <path d="M198 150h18l10-20 16 40 16-40 16 40 10-20h16" strokeWidth="2" />
            <path d="M342 150v-46" strokeDasharray="4 4" strokeWidth="2" />
          </g>
          <g fill="#bfe8cf" fontSize="13">
            <text x="22" y="28" fontSize="15">{place}</text>
            <text x="378" y="28" textAnchor="end" fontSize="15">Normal</text>
            <text x="45" y="190" textAnchor="middle">Tank</text>
            <text x="130" y="190" textAnchor="middle">Pump</text>
            <text x="249" y="208" textAnchor="middle">Heat exchanger</text>
            <text x="22" y="262">{tag}</text>
          </g>
          <rect x="306" y="66" width="78" height="38" rx="3" fill="#bfe8cf" />
          <text x="345" y="92" textAnchor="middle" fontSize="21" fontWeight="700" fill="#12372a">{value}</text>
          <text x="378" y="268" textAnchor="end" fontSize="58" fontWeight="700" fill="#ffffff">
            {value}<tspan fontSize="22" fontWeight="400" dx="8">bar</tspan>
          </text>
        </svg>
      </div>
      <p className="max-w-80 text-center text-sm leading-tight">
        {snapshot.attack ? "Everything looks normal here. That is the problem." : "Everything looks normal here."}
      </p>
    </section>
  );
}
