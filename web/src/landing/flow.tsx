/** The way of one number, from the pipe to the alarm. Drawn from top to bottom, so it can be read on a phone too. */

interface Stop {
  x: number;
  y: number;
  wide: number;
  name: string;
  what: string[];
  dark?: boolean;
}

const STOPS: Stop[] = [
  { x: 190, y: 0, wide: 180, name: "The pipe", what: ["Real pressure"] },
  { x: 0, y: 110, wide: 172, name: "Controller", what: ["Sends numbers over", "the control network"] },
  { x: 194, y: 110, wide: 172, name: "Gauge, camera", what: ["Own cable and own", "small computer"] },
  { x: 388, y: 110, wide: 172, name: "Other sensors", what: ["Flow, level, heat,", "turbine, valves"] },
  { x: 0, y: 250, wide: 172, name: "Control screen", what: ["The number that", "people believe"], dark: true },
  { x: 194, y: 250, wide: 172, name: "Vision transformer", what: ["Marks the needle,", "geometry reads it"] },
  { x: 388, y: 250, wide: 172, name: "Plant transformer", what: ["Which pressure", "would fit the rest?"] },
  { x: 95, y: 392, wide: 370, name: "Judge", what: ["Compares all three every second. Names", "the one that is wrong."], dark: true },
  { x: 0, y: 512, wide: 172, name: "Alarm", what: ["Within seconds"] },
  { x: 194, y: 512, wide: 172, name: "Report", what: ["Advice with sources,", "checked by a program"] },
  { x: 388, y: 512, wide: 172, name: "Log", what: ["Shows if somebody", "changed it"] },
];

const WIRES: [string, boolean][] = [
  ["M240 52V80H86V104", false],
  ["M280 52V104", false],
  ["M320 52V80H474V104", false],
  ["M86 180V244", true],
  ["M280 180V244", false],
  ["M474 180V244", false],
  ["M86 320V356H170V386", true],
  ["M280 320V386", false],
  ["M474 320V356H390V386", false],
  ["M170 462V486H86V506", false],
  ["M280 462V506", false],
  ["M390 462V486H474V506", false],
];

export function Flow() {
  return (
    <figure>
      <svg viewBox="0 0 560 590" className="w-full" role="img" aria-labelledby="flow-title">
        <title id="flow-title">
          The pressure reaches the judge in three ways: through the controller and the control screen, through the camera on the gauge, and
          through the other sensors. The judge raises the alarm, orders the report and writes the log.
        </title>
        <defs>
          {[["good", "#12372a"], ["bad", "#b3201a"]].map(([id, colour]) => (
            <marker key={id} id={id} viewBox="0 0 10 10" refX="7" refY="5" markerWidth="6" markerHeight="6" orient="auto">
              <path d="M0 0 10 5 0 10Z" fill={colour} />
            </marker>
          ))}
        </defs>
        {WIRES.map(([d, bad]) => (
          <path key={d} d={d} fill="none" stroke={bad ? "#b3201a" : "#12372a"} strokeWidth={bad ? 3 : 2.5} strokeDasharray={bad ? "7 5" : ""}
            markerEnd={`url(#${bad ? "bad" : "good"})`} />
        ))}
        {STOPS.map((s) => (
          <g key={s.name}>
            <rect x={s.x} y={s.y} width={s.wide} height={34 + s.what.length * 18} rx="4" fill={s.dark ? "#12372a" : "#fafcf9"} />
            <text x={s.x + 12} y={s.y + 23} fontSize="16" fontWeight="700" fill={s.dark ? "#ffffff" : "#12372a"}>{s.name}</text>
            {s.what.map((line, i) => (
              <text key={line} x={s.x + 12} y={s.y + 42 + i * 18} fontSize="14" fill={s.dark ? "#bfe8cf" : "#3b5f4e"}>{line}</text>
            ))}
          </g>
        ))}
      </svg>
      <figcaption className="mt-3">
        The red way is where a hacker in the network changes the number. The other sensors use the same network, but there a hacker must fake
        many values that still fit together.
      </figcaption>
    </figure>
  );
}
