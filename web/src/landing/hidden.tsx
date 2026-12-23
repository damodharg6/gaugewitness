import hidden from "./hidden.json";

const HIGH = 250;
const LEFT = 40;
const BOTTOM = 34;

function Chart({ wide: WIDE, minutes, className }: { wide: number; minutes: number[]; className: string }) {
  const { values, step, from, shown } = hidden;
  const end = from + (values.length - 1) * step;
  const x = (s: number) => LEFT + ((s - from) / (end - from)) * (WIDE - LEFT - 8);
  const y = (v: number) => 14 + ((1.5 - v) / 0.7) * (HIGH - 14 - BOTTOM);
  const line = values.map((v, i) => `${x(from + i * step).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  return (
      <svg viewBox={`0 0 ${WIDE} ${HIGH}`} className={`w-full ${className}`} role="img"
        aria-label={`The screen shows about 0.97 bar for ${shown} seconds of the attack and then jumps to ${Math.max(...values).toFixed(2)} bar`}>
        <rect x={x(0)} y="14" width={x(shown) - x(0)} height={HIGH - 14 - BOTTOM} fill="#f6d77a" opacity="0.45" />
        {[0.8, 1, 1.2, 1.4].map((v) => (
          <g key={v}>
            <line x1={LEFT} x2={WIDE - 8} y1={y(v)} y2={y(v)} stroke="#d4e0d6" />
            <text x={LEFT - 6} y={y(v) + 4} textAnchor="end" fontSize="13" fill="#3b5f4e">{v.toFixed(1)}</text>
          </g>
        ))}
        <text x={x(shown / 2)} y="34" textAnchor="middle" fontSize="14" fill="#7a4a00">real pressure hidden</text>
        <polyline points={line} fill="none" stroke="#2457a6" strokeWidth="2.5" strokeLinejoin="round" />
        {minutes.map((m) => m * 60).map((s) => (
          <text key={s} x={x(s)} y={HIGH - 12} textAnchor="middle" fontSize="13" fill="#3b5f4e">{s === 0 ? "start" : `${s / 60} min`}</text>
        ))}
      </svg>
  );
}

/** The recorded screen value during attack AP02 of the HAI recording. */
export function HiddenChart() {
  return (
    <figure className="bg-enamel p-4">
      <Chart wide={500} minutes={[0, 1, 2, 3, 4, 5]} className="hidden sm:block" />
      <Chart wide={360} minutes={[0, 2, 4]} className="sm:hidden" />
      <figcaption className="mt-2 text-sm text-moss">
        Pressure on the control screen in bar, 12 August 2022. Recording: <a href="https://github.com/icsdataset/hai">HAI data set</a>, CC BY 4.0.
      </figcaption>
    </figure>
  );
}
