import { useEffect, useRef, useState } from "react";

const CALM = 1.14;
const PEAK = 1.55;
const START = 135; // degrees, where the scale begins
const SWEEP = 270;
const TOP = 2.5;

const at = (value: number, radius: number): [number, number] => {
  const a = ((START + (value / TOP) * SWEEP) * Math.PI) / 180;
  return [100 + radius * Math.cos(a), 100 + radius * Math.sin(a)];
};

/** A pressure gauge as it hangs on the wall. */
function Gauge({ value }: { value: number }) {
  const marks = Array.from({ length: 51 }, (_, i) => i / 20);
  const [ax, ay] = at(0, 78);
  const [bx, by] = at(TOP, 78);
  return (
    <svg viewBox="0 0 200 200" className="w-full" role="img" aria-label={`The gauge shows ${value.toFixed(2)} bar`}>
      <circle cx="100" cy="100" r="98" fill="#12372a" />
      <circle cx="100" cy="100" r="90" fill="#fafcf9" />
      <path d={`M${ax} ${ay}A78 78 0 1 1 ${bx} ${by}`} fill="none" stroke="#12372a" strokeWidth="1" />
      {marks.map((m, i) => {
        const [x1, y1] = at(m, 78);
        const [x2, y2] = at(m, i % 10 === 0 ? 67 : 73);
        return <line key={m} x1={x1} y1={y1} x2={x2} y2={y2} stroke="#12372a" strokeWidth={i % 10 === 0 ? 2.2 : 0.9} />;
      })}
      {[0, 0.5, 1, 1.5, 2, 2.5].map((n) => {
        const [x, y] = at(n, 56);
        return <text key={n} x={x} y={y + 4.5} textAnchor="middle" fontSize="13" fill="#12372a">{n}</text>;
      })}
      <text x="100" y="146" textAnchor="middle" fontSize="12" fill="#3b5f4e">bar</text>
      <g transform={`rotate(${START + (value / TOP) * SWEEP} 100 100)`}>
        <path d="M78 97.4 168 99.2V100.8L78 102.6Z" fill="#b3201a" />
      </g>
      <circle cx="100" cy="100" r="8" fill="#12372a" />
    </svg>
  );
}

/** Seconds of the short scene: calm, the lie begins, the needle climbs, the alarm. */
const LIE = 2.2;
const ALARM = 5.4;
const END = 8;

function scene(t: number) {
  const climb = Math.min(1, Math.max(0, (t - LIE - 0.4) / 4.2));
  const smooth = climb * climb * (3 - 2 * climb);
  const tremble = 0.006 * Math.sin(t * 9) + 0.004 * Math.sin(t * 23);
  return { needle: CALM + (PEAK - CALM) * smooth + tremble, lying: t > LIE, alarm: t > ALARM };
}

export function Scene() {
  const still = useRef(typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches);
  const [time, setTime] = useState(still.current ? END : 0);
  const [round, setRound] = useState(0);
  useEffect(() => {
    if (still.current && round === 0) return;
    let frame = 0;
    let start: number | null = null;
    const step = (now: number) => {
      start ??= now;
      const t = (now - start) / 1000;
      setTime(Math.min(t, END));
      if (t < END) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [round]);
  const { needle, lying, alarm } = scene(time);
  return (
    <figure className="grid grid-cols-2 gap-x-3 gap-y-3 lg:grid-cols-[19rem_1fr_19rem] lg:gap-x-6">
      <div>
        <Gauge value={needle} />
        <p className="mt-2 text-center text-sm sm:text-base">The gauge on the pipe</p>
      </div>
      <div className="flex flex-col lg:order-3">
        <div className="flex grow flex-col justify-center rounded-md bg-bottle p-3 text-glow sm:p-7">
          <p className="text-sm sm:text-lg">Outlet pressure</p>
          <p className="text-4xl font-bold tabular-nums text-white sm:text-7xl">{CALM.toFixed(2)}</p>
          <p className="text-sm sm:text-lg">bar, normal</p>
        </div>
        <p className="mt-2 text-center text-sm sm:text-base">The control screen</p>
      </div>
      <div className={`col-span-2 flex min-h-36 flex-col justify-center rounded-md px-5 py-4 transition-colors duration-300 lg:order-2 lg:col-span-1 lg:mb-8 lg:px-8 ${alarm ? "bg-signal text-white" : "bg-enamel"}`}>
        <p className="text-2xl font-bold leading-tight text-balance lg:text-4xl">
          {alarm ? "The control screen is wrong. Trust the gauge." : lying ? "A hacker freezes the number. The pressure climbs." : "The screen and the gauge agree."}
        </p>
        <button type="button" className={`mt-3 min-h-8 self-start underline underline-offset-4 ${time < END ? "invisible" : ""}`} onClick={() => setRound(round + 1)}>
          Play again
        </button>
      </div>
    </figure>
  );
}
