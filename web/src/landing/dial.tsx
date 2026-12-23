import type { ReactNode, Ref } from "react";

export const CALM = 1.14; // bar, what the screen keeps showing
export const PEAK = 1.55; // bar, what the other sensors fit to in the chapter about the witnesses
export const LIMIT = 2; // bar, where the red mark of the gauge begins
const START = 135; // degrees, where the scale begins
const SWEEP = 270;
const TOP = 2.5;

export const turn = (bar: number) => START + (bar / TOP) * SWEEP;

export function at(bar: number, radius: number): [number, number] {
  const a = (turn(bar) * Math.PI) / 180;
  return [100 + radius * Math.cos(a), 100 + radius * Math.sin(a)];
}

function arc(from: number, to: number, radius: number): string {
  const [ax, ay] = at(from, radius);
  const [bx, by] = at(to, radius);
  return `M${ax} ${ay}A${radius} ${radius} 0 ${((to - from) / TOP) * SWEEP > 180 ? 1 : 0} 1 ${bx} ${by}`;
}

export interface Shown {
  /** The needle as the screen would have it. */
  ghost: boolean;
  /** The seven points that the vision transformer marks. */
  marks: boolean;
  /** The pressure that would fit the other sensors. */
  band: boolean;
  /** The part of the scale that the screen hides, up to the needle. */
  gap: boolean;
}

const Layer = ({ on, children }: { on: boolean; children: ReactNode }) => (
  <g style={{ opacity: on ? 1 : 0, transition: "opacity 350ms" }} aria-hidden={!on}>{children}</g>
);

/** The gauge that stays on the page while the reader scrolls. `needle` is turned from outside, without a new drawing. */
export function Dial({ needle, tip, gap, shown }: { needle: Ref<SVGGElement>; tip: Ref<SVGGElement>; gap: Ref<SVGPathElement>; shown: Shown }) {
  const lines = Array.from({ length: 51 }, (_, i) => i / 20);
  return (
    <svg viewBox="0 0 200 200" className="size-full overflow-visible" aria-hidden="true">
      <circle cx="100" cy="100" r="99" fill="#12372a" />
      <circle cx="100" cy="100" r="92" fill="#fafcf9" />
      <Layer on={shown.band}>
        <path d={arc(PEAK - 0.12, PEAK + 0.12, 89.5)} fill="none" stroke="#3e8e5f" strokeWidth="5" />
      </Layer>
      <Layer on={shown.gap}>
        <path ref={gap} d={arc(CALM, TOP, 84)} pathLength={TOP - CALM} strokeDasharray="0 9" fill="none" stroke="#b3201a" strokeWidth="6" />
      </Layer>
      <path d={arc(0, TOP, 79)} fill="none" stroke="#12372a" strokeWidth="0.7" />
      <path d={arc(LIMIT, TOP, 77)} fill="none" stroke="#b3201a" strokeWidth="4" />
      {lines.map((bar, i) => {
        const [x1, y1] = at(bar, 79);
        const [x2, y2] = at(bar, i % 10 === 0 ? 70 : i % 2 === 0 ? 74 : 76);
        return <line key={bar} x1={x1} y1={y1} x2={x2} y2={y2} stroke="#12372a" strokeWidth={i % 10 === 0 ? 1.6 : 0.6} />;
      })}
      {[0, 0.5, 1, 1.5, 2, 2.5].map((bar) => {
        const [x, y] = at(bar, 60);
        return <text key={bar} x={x} y={y + 3.6} textAnchor="middle" fontSize="11" fill="#12372a">{bar}</text>;
      })}
      <text x="100" y="138" textAnchor="middle" fontSize="9" fill="#3b5f4e">bar</text>
      <Layer on={shown.ghost}>
        <g transform={`rotate(${turn(CALM)} 100 100)`}>
          <path d="M112 100H174" stroke="#2457a6" strokeWidth="1.6" strokeDasharray="3.4 2.6" />
        </g>
      </Layer>
      <g ref={needle} transform={`rotate(${turn(CALM)} 100 100)`}>
        <path d="M79 98.2 172 99.5V100.5L79 101.8Z" fill="#b3201a" />
      </g>
      <circle cx="100" cy="100" r="6.5" fill="#12372a" />
      <Layer on={shown.marks}>
        {[0, 0.625, 1.25, 1.875, 2.5].map((bar) => {
          const [x, y] = at(bar, 79);
          return <circle key={bar} cx={x} cy={y} r="2.6" fill="#ffffff" stroke="#2457a6" strokeWidth="1.2" />;
        })}
        <circle cx="100" cy="100" r="2.6" fill="#ffffff" stroke="#2457a6" strokeWidth="1.2" />
        <g ref={tip} transform={`rotate(${turn(CALM)} 100 100)`}>
          <circle cx="171" cy="100" r="2.6" fill="#ffffff" stroke="#2457a6" strokeWidth="1.2" />
        </g>
      </Layer>
    </svg>
  );
}
