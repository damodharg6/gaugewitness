import measured from "./measured.json";

const { attacks, reader } = measured;
const { calm, hidden } = attacks.names;
const again = attacks.again;
const share = (value: number, digits = 1) => `${(value * 100).toFixed(digits)} %`;

/** A ruler as long as the slowest alarm. Every stroke is one attack seen by one camera. */
function Delays() {
  const end = Math.ceil(Math.max(...attacks.kinds.flatMap((k) => k.seconds)) / 60) * 60;
  const marks = Array.from({ length: 5 }, (_, i) => (end / 4) * i);
  return (
    <figure className="space-y-5">
      {attacks.kinds.map(({ title, seconds, missed, middle }) => (
        <div key={title}>
          <p className="flex flex-wrap items-baseline justify-between gap-x-4">
            <strong>{title}</strong>
            <span className="text-base text-moss">
              {middle === null ? "never found" : `half within ${middle} s`}
              {missed > 0 && `, ${missed} of ${missed + seconds.length} missed`}
            </span>
          </p>
          <svg viewBox="0 0 1000 40" preserveAspectRatio="none" className="mt-1 h-8 w-full border-b border-line bg-enamel" aria-hidden="true">
            {seconds.map((s, i) => (
              <line key={i} x1={(s / end) * 1000} x2={(s / end) * 1000} y1={6} y2={40} className="stroke-bottle" strokeWidth={2.5} strokeOpacity={0.55} vectorEffect="non-scaling-stroke" />
            ))}
          </svg>
        </div>
      ))}
      <div aria-hidden="true" className="-mt-4 flex justify-between font-mono text-sm text-moss">
        {marks.map((m) => <span key={m}>{m} s</span>)}
      </div>
      <figcaption className="text-base text-moss">
        Seconds from the start of the lie to the alarm. Each stroke is one attack, seen by one of {attacks.cameras} cameras.
      </figcaption>
    </figure>
  );
}

export function Results() {
  const [used, ...others] = reader.readers;
  if (!used) return null;
  return (
    <>
      <p>
        We lied to the screen {attacks.different} times, and each time {attacks.cameras} cameras watched the gauge, from a clean view to a dirty
        glass in the dark. The system found <strong>{attacks.found} of {attacks.runs}</strong> lies, half of them within{" "}
        <strong>{attacks.middle} seconds</strong>. In {attacks.hours} hours of normal running it raised {attacks.false_alarms || "no"} false{" "}
        {attacks.false_alarms === 1 ? "alarm" : "alarms"}, with each camera installed once.
      </p>
      <p>
        The moment of the installation matters. We installed the cameras again at other moments, {again.installations} times in all, and{" "}
        {again.false} of these installations led to a false alarm later, {again.worst_false} of them with the camera “{again.worst}”. There the
        network reads a little too much when the needle stands high, and one correction from the installation cannot repair that.
      </p>
      <Delays />
      <p>
        Without the camera, the same plant model found {attacks.without_camera} of the {attacks.different} lies. But as an alarm of its own it
        also raises {attacks.false_without_camera} false ones a day, and nobody listens to such an alarm for long.
      </p>
      <h3 className="pt-4 text-2xl">Naming the liar</h3>
      <p>
        This is harder than the alarm. While the plant ran normally, the system named the screen in{" "}
        <strong>{calm.screen} of {calm.runs}</strong> cases. When a real attack was hidden behind the lie, the other sensors were often confused
        too. Then it named the screen <strong>{hidden.screen} of {hidden.runs}</strong> times, said “not clear, go and look” {hidden.open} times,
        and wrongly blamed the camera {hidden.camera} times. The control room plays an attack in which it can tell.
      </p>
      <h3 className="pt-4 text-2xl">Reading real gauges</h3>
      <p>
        On {reader.photos} photographs of real gauges, the reading was off by <strong>{share(used.marked)}</strong> of the scale (median) if a
        person had marked the scale once, as when a camera is mounted. Without marks it was {share(used.alone)}. A person’s own marks reach{" "}
        {share(reader.person)}.
      </p>
      {others.length > 0 && (
        <div className="overflow-x-auto" role="region" aria-label="Comparison of four networks" tabIndex={0}>
          <table className="w-full text-base">
            <caption className="pb-2 text-left text-moss">Median error of four networks, in % of the scale. All had the same lessons.</caption>
            <thead>
              <tr className="border-b-2 border-bottle text-left align-bottom">
                <th scope="col" className="py-2 pr-4">Network</th>
                <th scope="col" className="py-2 pr-4 text-right">Drawn gauges</th>
                <th scope="col" className="py-2 pr-4 text-right">Photos, scale marked</th>
                <th scope="col" className="py-2 text-right">Photos, no marks</th>
              </tr>
            </thead>
            <tbody>
              {reader.readers.map((r) => (
                <tr key={r.title} className="border-b border-line">
                  <th scope="row" className="py-2 pr-4 text-left font-normal">{r.title}</th>
                  <td className="py-2 pr-4 text-right tabular-nums">{share(r.drawn, 2)}</td>
                  <td className="py-2 pr-4 text-right tabular-nums">{share(r.marked)}</td>
                  <td className="py-2 text-right tabular-nums">{share(r.alone)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
