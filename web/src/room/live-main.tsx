import "../index.css";
import { StrictMode, useEffect, useState, useSyncExternalStore } from "react";
import { createRoot } from "react-dom/client";
import { Ask } from "./ask";
import { LiveRoom } from "./live";
import { Log, Report } from "./papers";
import { Recorder, Values } from "./recorder";
import { Board, GaugeOnPipe, PlantScreen } from "./wall";

function App() {
  const [room] = useState(() => new LiveRoom());
  const { snapshot, site, report, connected } = useSyncExternalStore(room.subscribe, () => room.state);
  useEffect(() => {
    room.start();
    return () => room.stop();
  }, [room]);
  return (
    <>
      {!connected && <p role="alert" className="bg-plate px-5 py-3 sm:px-10">No connection to the witness. These values are not live. Trying again.</p>}
      <Board snapshot={snapshot} name={<><span className="font-bold">GaugeWitness</span><span>{site ? `${site.name}, ${site.tag}` : "Connecting"}</span></>} />
      <main>
        <div className="wall">
          <GaugeOnPipe snapshot={snapshot} canvas={room.canvas} />
          <PlantScreen snapshot={snapshot} {...(site && { place: site.name, tag: site.tag })} />
          <Recorder moments={snapshot.moments} />
        </div>
        <div className="desktop">
          <Report incident={snapshot.incidents[0]} report={report} empty="No alarm since the last start."
            note={(name) => `${name} wrote this text from the sources, and a program checked it. The numbers are measured.`} />
          <Log log={snapshot.log} broken={snapshot.broken} />
        </div>
        <div className="shelf">
          <Ask />
          <Values moments={snapshot.moments} />
        </div>
      </main>
    </>
  );
}

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
