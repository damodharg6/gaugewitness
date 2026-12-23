import "../index.css";
import { StrictMode, useEffect, useState, useSyncExternalStore } from "react";
import { createRoot } from "react-dom/client";
import { Ask } from "./ask";
import { Log, Report } from "./incident";
import { LiveRoom } from "./live";
import { CameraPanel, Plate, ScreenPanel } from "./panels";
import { Trend } from "./trend";

function App() {
  const [room] = useState(() => new LiveRoom());
  const { snapshot, site, report, connected } = useSyncExternalStore(room.subscribe, () => room.state);
  useEffect(() => {
    room.start();
    return () => room.stop();
  }, [room]);
  return (
    <>
      <header className="page flex flex-wrap items-baseline justify-between gap-x-6 py-4">
        <span className="text-lg font-bold">GaugeWitness</span>
        <span>{site ? `${site.name}, ${site.tag}` : "Connecting"}</span>
      </header>
      <main className="page space-y-4 pb-16">
        {!connected && <p role="alert" className="rounded-md bg-plate px-5 py-3">No connection to the witness. These values are not live. Trying again.</p>}
        <Plate snapshot={snapshot} />
        <div className="grid gap-4 md:grid-cols-2">
          <CameraPanel snapshot={snapshot} canvas={room.canvas} />
          <ScreenPanel snapshot={snapshot} />
        </div>
        <Trend moments={snapshot.moments} />
        <div className="grid items-start gap-4 lg:grid-cols-[3fr_2fr]">
          <Report incident={snapshot.incidents[0]} report={report} empty="No alarm since the last start."
            note={(name) => `${name} wrote this text from the sources, and a program checked it. The numbers are measured.`} />
          <Log log={snapshot.log} broken={snapshot.broken} />
        </div>
        <Ask />
      </main>
    </>
  );
}

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
