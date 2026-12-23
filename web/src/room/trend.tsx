import { useState } from "react";
import { KEEP, type Moment } from "./room";

const WIDE = 960;
const HIGH = 240;
const LEFT = 44;
const RIGHT = 150;
const BOTTOM = 26;
const TOP_SPACE = 10;

const LINES = [
  { key: "screen", name: "Control screen", colour: "#2457a6", dash: "" },
  { key: "gauge", name: "Gauge, by camera", colour: "#b4530a", dash: "" },
  { key: "expected", name: "Other sensors say", colour: "#3e8e5f", dash: "6 5" },
] as const;

function path(moments: readonly Moment[], x: (i: number) => number, y: (v: number) => number, key: (typeof LINES)[number]["key"]) {
  let pen = "M";
  let out = "";
  moments.forEach((m, i) => {
    const value = m[key];
    if (value !== null) out += `${pen}${x(i).toFixed(1)} ${y(value).toFixed(1)}`;
    pen = value === null ? "M" : "L";
  });
  return out;
}

/** The last three minutes of all three witnesses. */
export function Trend({ moments }: { moments: readonly Moment[] }) {
  const [at, setAt] = useState<number | null>(null);
  const values = moments.flatMap((m) => [m.screen, m.expected, m.gauge]).filter((v) => v !== null);
  const low = Math.floor((Math.min(...values, 1) - 0.05) * 5) / 5;
  const high = Math.ceil((Math.max(...values, 1.4) + 0.05) * 5) / 5;
  const shift = KEEP - moments.length;
  const x = (i: number) => LEFT + ((i + shift) / (KEEP - 1)) * (WIDE - LEFT - RIGHT);
  const y = (v: number) => TOP_SPACE + ((high - v) / (high - low)) * (HIGH - TOP_SPACE - BOTTOM);
  const ticks = Array.from({ length: Math.round((high - low) / 0.2) + 1 }, (_, i) => low + i * 0.2);
  const last = moments.at(-1);
  const under = at === null ? null : (moments[at] ?? null);

  // The names at the right end move apart if the lines end close together
  const ends = LINES.map((l) => ({ ...l, value: last?.[l.key] ?? null })).filter((l) => l.value !== null)
    .map((l) => ({ ...l, place: y(l.value!) })).toSorted((a, b) => a.place - b.place);
  ends.forEach((e, i) => {
    if (i) e.place = Math.max(e.place, ends[i - 1]!.place + 17);
  });
  const over = (ends.at(-1)?.place ?? 0) - (HIGH - BOTTOM);
  if (over > 0) for (const e of ends) e.place -= over;

  return (
    <figure className="panel">
      <figcaption className="flex flex-wrap items-baseline justify-between gap-x-6">
        <span className="text-lg font-bold">The last three minutes, in bar</span>
        <span className="font-mono text-sm tabular-nums text-moss" aria-hidden="true">
          {under
            ? `${moments.length - 1 - at!} s ago: screen ${under.screen.toFixed(2)}, gauge ${under.gauge?.toFixed(2) ?? "–"}, sensors ${under.expected?.toFixed(2) ?? "–"}`
            : " "}
        </span>
      </figcaption>
      <svg viewBox={`0 0 ${WIDE} ${HIGH}`} className="mt-2 hidden w-full sm:block" role="img"
        aria-label={last ? `Screen ${last.screen.toFixed(2)}, gauge ${last.gauge?.toFixed(2) ?? "not readable"}, other sensors ${last.expected?.toFixed(2) ?? "unknown"} bar` : "No values yet"}
        onPointerMove={(e) => {
          const box = e.currentTarget.getBoundingClientRect();
          const share = (((e.clientX - box.left) / box.width) * WIDE - LEFT) / (WIDE - LEFT - RIGHT);
          const i = Math.round(share * (KEEP - 1)) - shift;
          setAt(i >= 0 && i < moments.length ? i : null);
        }}
        onPointerLeave={() => setAt(null)}>
        {ticks.map((v) => (
          <g key={v.toFixed(1)}>
            <line x1={LEFT} x2={WIDE - RIGHT} y1={y(v)} y2={y(v)} stroke="#d4e0d6" />
            <text x={LEFT - 8} y={y(v) + 4} textAnchor="end" fontSize="13" fill="#3b5f4e">{v.toFixed(1)}</text>
          </g>
        ))}
        {[180, 120, 60, 0].map((s) => (
          <text key={s} x={x(moments.length - 1 - s)} y={HIGH - 6} textAnchor={s === 180 ? "start" : "middle"} fontSize="13" fill="#3b5f4e">
            {s === 0 ? "now" : `${s / 60} min ago`}
          </text>
        ))}
        {LINES.toReversed().map((l) => (
          <path key={l.key} d={path(moments, x, y, l.key)} fill="none" stroke={l.colour} strokeWidth="2.5" strokeDasharray={l.dash} strokeLinejoin="round" />
        ))}
        {ends.map((e) => (
          <text key={e.key} x={WIDE - RIGHT + 10} y={e.place + 4} fontSize="14" fill="#12372a">
            <tspan fill={e.colour} fontWeight="700">{e.dash ? "╍ " : "━ "}</tspan>{e.name}
          </text>
        ))}
        {under && <line x1={x(at!)} x2={x(at!)} y1={TOP_SPACE} y2={HIGH - BOTTOM} stroke="#12372a" strokeDasharray="2 3" />}
      </svg>
      <SmallTrend moments={moments} low={low} high={high} />
      <details className="mt-2 text-sm">
        <summary className="py-1">Show the values as a table</summary>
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
    </figure>
  );
}

/** For phones: the same lines without text inside the drawing, and the names below. */
function SmallTrend({ moments, low, high }: { moments: readonly Moment[]; low: number; high: number }) {
  const x = (i: number) => ((i + KEEP - moments.length) / (KEEP - 1)) * 300;
  const y = (v: number) => ((high - v) / (high - low)) * 150;
  return (
    <div className="mt-2 sm:hidden">
      <svg viewBox="0 0 300 150" className="w-full" aria-hidden="true">
        {LINES.toReversed().map((l) => (
          <path key={l.key} d={path(moments, x, y, l.key)} fill="none" stroke={l.colour} strokeWidth="2" strokeDasharray={l.dash && "5 4"} />
        ))}
      </svg>
      <ul className="mt-2 text-sm">
        {LINES.map((l) => (
          <li key={l.key} className="flex justify-between gap-3">
            <span><span aria-hidden="true" style={{ color: l.colour }} className="font-bold">{l.dash ? "╍ " : "━ "}</span>{l.name}</span>
            <span className="font-mono tabular-nums">{moments.at(-1)?.[l.key]?.toFixed(2) ?? "–"}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
