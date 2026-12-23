import type { ReactNode } from "react";

interface BoxProps {
  x: number;
  y: number;
  wide: number;
  title: string;
  lines: string[];
  dark?: boolean;
}

function Box({ x, y, wide, title, lines, dark = false }: BoxProps) {
  const high = 34 + lines.length * 18;
  return (
    <g>
      <rect x={x} y={y} width={wide} height={high} rx="6" fill={dark ? "#12372a" : "#fafcf9"} />
      <text x={x + 14} y={y + 24} fontSize="16" fontWeight="700" fill={dark ? "#ffffff" : "#12372a"}>{title}</text>
      {lines.map((l, i) => (
        <text key={l} x={x + 14} y={y + 43 + i * 18} fontSize="14" fill={dark ? "#bfe8cf" : "#3b5f4e"}>{l}</text>
      ))}
    </g>
  );
}

const Wire = ({ d, bad = false }: { d: string; bad?: boolean }) => (
  <path d={d} fill="none" stroke={bad ? "#b3201a" : "#12372a"} strokeWidth="2.5" strokeDasharray={bad ? "7 5" : ""} markerEnd={`url(#${bad ? "bad" : "good"})`} />
);

/** From the pipe to the alarm. Three ways lead to the judge, and the camera's way does not use the control network. */
export function Workflow() {
  return (
    <>
      <svg viewBox="0 0 1060 470" className="mt-8 hidden w-full lg:block" role="img" aria-labelledby="flow-text">
        <title id="flow-text">The pressure reaches the judge in three ways: through the control screen, through the camera on the gauge, and through the other sensors.</title>
        <defs>
          {[["good", "#12372a"], ["bad", "#b3201a"]].map(([id, colour]) => (
            <marker key={id} id={id} viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto">
              <path d="M0 0 10 5 0 10Z" fill={colour} />
            </marker>
          ))}
        </defs>
        <Box x={0} y={190} wide={150} title="The plant" lines={["Real pressure", "in a real pipe"]} />
        <Box x={220} y={20} wide={200} title="Controller" lines={["Sends numbers over", "the control network"]} />
        <Box x={220} y={190} wide={200} title="Gauge and camera" lines={["A needle, moved by", "the pressure itself"]} />
        <Box x={220} y={360} wide={200} title="Other sensors" lines={["Flow, level, heat,", "turbine, valves"]} />
        <Box x={490} y={20} wide={220} title="Control screen" lines={["The number that", "people believe"]} dark />
        <Box x={490} y={190} wide={220} title="Vision transformer" lines={["Marks seven points,", "geometry gives the value"]} />
        <Box x={490} y={360} wide={220} title="Plant transformer" lines={["Says which pressure", "would fit the rest"]} />
        <Box x={780} y={181} wide={120} title="Judge" lines={["Compares all", "three, every", "second"]} dark />
        <Box x={950} y={60} wide={110} title="Alarm" lines={["Who is wrong,", "in seconds"]} />
        <Box x={950} y={190} wide={110} title="Report" lines={["What to do,", "with sources"]} />
        <Box x={950} y={320} wide={110} title="Log" lines={["Shows if it", "was changed"]} />
        <Wire d="M150 215C190 215 180 55 214 55" />
        <Wire d="M150 225H214" />
        <Wire d="M150 235C190 235 180 395 214 395" />
        <Wire d="M420 55H484" bad />
        <Wire d="M420 225H484" />
        <Wire d="M420 395H484" />
        <Wire d="M710 55C760 55 745 205 774 205" bad />
        <Wire d="M710 225H774" />
        <Wire d="M710 395C760 395 745 245 774 245" />
        <Wire d="M900 205C930 205 925 95 944 95" />
        <Wire d="M900 225H944" />
        <Wire d="M900 245C930 245 925 355 944 355" />
        <text x="428" y="118" fontSize="14" fill="#8a1813">A hacker in the network can</text>
        <text x="428" y="136" fontSize="14" fill="#8a1813">change this number easily</text>
        <text x="428" y="288" fontSize="14" fill="#12372a">Own cable, own computer,</text>
        <text x="428" y="306" fontSize="14" fill="#12372a">no way in from the network</text>
        <text x="428" y="458" fontSize="14" fill="#12372a">Also in the network, but here a hacker must fake many values that still fit together</text>
      </svg>
      <ol className="mt-6 space-y-3 lg:hidden">
        <Row title="The screen">The controller sends a number over the control network. A hacker can change it there.</Row>
        <Row title="The gauge">A camera looks at the needle. A vision transformer marks seven points, and geometry turns them into a value.</Row>
        <Row title="The other sensors">A second transformer looks at the other values and says which pressure would fit. A hacker would have to fake many of them at once.</Row>
        <Row title="The judge">It compares all three every second and says who is wrong. Then come the alarm, a report with sources, and a log that shows if somebody changed it.</Row>
      </ol>
    </>
  );
}

const Row = ({ title, children }: { title: string; children: ReactNode }) => (
  <li className="panel"><strong className="block">{title}</strong>{children}</li>
);
