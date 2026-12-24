import { useEffect, useRef, useState } from "react";
import { KEEP, type Moment } from "./room";

const EDGE = 20; // the strip with the holes
const HEAD = 34; // the pens

const PENS = [
  { key: "screen", name: "Control screen", colour: "#2457a6", dash: "" },
  { key: "gauge", name: "Gauge, by camera", colour: "#b4530a", dash: "" },
  { key: "expected", name: "Fits the other sensors", colour: "#3e8e5f", dash: "5 4" },
] as const;

type Pen = (typeof PENS)[number]["key"];

/** The size of the drawing in pixels, so that its letters are never stretched. */
function useSize() {
  const box = useRef<HTMLDivElement>(null);
  const [[wide, high], setSize] = useState([300, 252]);
  useEffect(() => {
    const watch = new ResizeObserver(([entry]) => setSize([entry!.contentRect.width, entry!.contentRect.height]));
    watch.observe(box.current!);
    return () => watch.disconnect();
  }, []);
  return { box, wide: wide!, high: high! };
}

/** A paper recorder: three pens, and the paper moves down. The newest second is at the top. */
export function Recorder({ moments }: { moments: readonly Moment[] }) {
  const [at, setAt] = useState<number | null>(null); // seconds ago
  const { box, wide, high: tall } = useSize();
  const paper = tall - HEAD - 4;
  const values = moments.flatMap((m) => [m.screen, m.expected, m.gauge]).filter((v) => v !== null);
  const low = Math.floor((Math.min(...values, 1) - 0.05) * 5) / 5;
  const high = Math.ceil((Math.max(...values, 1.4) + 0.05) * 5) / 5;
  const x = (v: number) => EDGE + 8 + ((v - low) / (high - low)) * (wide - 2 * EDGE - 16);
  const y = (ago: number) => HEAD + (ago / (KEEP - 1)) * paper;
  const ticks = Array.from({ length: Math.round((high - low) / 0.2) + 1 }, (_, i) => low + i * 0.2);
  const newest = moments.at(-1);
  const shown = (at === null ? null : moments.at(-1 - at)) ?? newest;

  function line(key: Pen): string {
    let pen = "M";
    let out = "";
    moments.forEach((m, i) => {
      const value = m[key];
      if (value !== null) out += `${pen}${x(value).toFixed(1)} ${y(moments.length - 1 - i).toFixed(1)}`;
      pen = value === null ? "M" : "L";
    });
    return out;
  }

  return (
    <section className="station col-span-2 lg:col-span-1" aria-labelledby="recorder-title">
      <h2 id="recorder-title" className="nameplate">The last three minutes, in bar</h2>
      <div ref={box} className="recorder">
        <svg viewBox={`0 0 ${wide} ${tall}`} className="block size-full touch-pan-y" role="img"
          aria-label={newest ? `Screen ${newest.screen.toFixed(2)}, gauge ${newest.gauge?.toFixed(2) ?? "not readable"}, other sensors ${newest.expected?.toFixed(2) ?? "unknown"} bar` : "No values yet"}
          onPointerMove={(e) => {
            const ago = Math.round(((e.clientY - e.currentTarget.getBoundingClientRect().top - HEAD) / paper) * (KEEP - 1));
            setAt(ago >= 0 && ago < moments.length ? ago : null);
          }}
          onPointerLeave={() => setAt(null)}>
          <rect y={HEAD} width={wide} height={tall - HEAD} fill="#fafcf9" />
          {Array.from({ length: Math.floor((tall - HEAD) / 20) }, (_, i) => HEAD + 12 + i * 20).map((cy) => (
            <g key={cy} fill="#8fae9b"><circle cx="9" cy={cy} r="3" /><circle cx={wide - 9} cy={cy} r="3" /></g>
          ))}
          {ticks.map((v) => (
            <g key={v.toFixed(1)}>
              <line x1={x(v)} x2={x(v)} y1={HEAD} y2={tall} stroke="#cfe0d3" />
              <text x={x(v)} y="13" textAnchor="middle" fontSize="12" fill="#12372a">{v.toFixed(1)}</text>
            </g>
          ))}
          {[60, 120].map((s) => (
            <g key={s}>
              <line x1={EDGE} x2={wide - EDGE} y1={y(s)} y2={y(s)} stroke="#cfe0d3" />
              <text x={EDGE + 4} y={y(s) - 4} fontSize="11" fill="#3b5f4e">{s / 60} min ago</text>
            </g>
          ))}
          {PENS.toReversed().map((p) => (
            <path key={p.key} d={line(p.key)} fill="none" stroke={p.colour} strokeWidth="2.2" strokeDasharray={p.dash} strokeLinejoin="round" />
          ))}
          <line x1="0" x2={wide} y1={HEAD - 7} y2={HEAD - 7} stroke="#12372a" strokeWidth="3" />
          {newest && PENS.toReversed().map((p) => {
            const value = newest[p.key];
            return value !== null && <path key={p.key} d={`M${x(value) - 6} ${HEAD - 13}h12v7l-6 9-6-9z`} fill={p.colour} stroke="#fafcf9" />;
          })}
          {at !== null && <line x1={EDGE} x2={wide - EDGE} y1={y(at)} y2={y(at)} stroke="#12372a" strokeDasharray="2 3" />}
        </svg>
      </div>
      <dl className="reading text-sm font-normal">
        {PENS.map((p) => (
          <div key={p.key} className="flex justify-between gap-3">
            <dt><span aria-hidden="true" style={{ color: p.colour }} className="font-bold">{p.dash ? "╍ " : "━ "}</span>{p.name}</dt>
            <dd className="font-bold tabular-nums">{shown?.[p.key]?.toFixed(2) ?? "–"}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

/** The same values for people who cannot use the drawing. */
export function Values({ moments }: { moments: readonly Moment[] }) {
  return (
    <details className="text-sm">
      <summary className="w-fit py-1">Show the recorder’s values as a table</summary>
      <table className="mt-2 w-full max-w-xl text-left tabular-nums">
        <thead><tr>{["Seconds ago", "Screen", "Gauge", "Other sensors"].map((h) => <th key={h} className="pr-4 font-bold">{h}</th>)}</tr></thead>
        <tbody>
          {moments.toReversed().filter((_, i) => i % 10 === 0).slice(0, 12).map((m, i) => (
            <tr key={m.second}>
              <td className="pr-4">{i * 10}</td>
              <td className="pr-4">{m.screen.toFixed(2)}</td>
              <td className="pr-4">{m.gauge?.toFixed(2) ?? "not readable"}</td>
              <td>{m.expected?.toFixed(2) ?? "–"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}
