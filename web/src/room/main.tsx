import "../index.css";
import { StrictMode, useEffect, useState, useSyncExternalStore } from "react";
import { createRoot } from "react-dom/client";
import { HAI } from "../links";
import { Ask } from "./ask";
import { CanvasCamera, openView } from "./canvas-camera";
import { Log, Report } from "./incident";
import { load, type Equipment } from "./load";
import { OwnGauge } from "./own";
import { Attacks, CameraPanel, Plate, ScreenPanel } from "./panels";
import { Room } from "./room";
import { Trend } from "./trend";

const VIEWS = [
  { id: "clean", name: "Clean glass, from the front" },
  { id: "side", name: "Seen from the side" },
  { id: "dirty", name: "Dirty glass" },
] as const;

const PREPARED = (name: string) =>
  `${name} wrote this text beforehand from the sources, and a program checked it. This website cannot run a language model, so only the measured numbers are put in live. In your own installation the text is written at the moment of the alarm.`;

interface Ready {
  room: Room;
  equipment: Equipment;
  first: CanvasCamera;
}

async function prepare(progress: (share: number) => void): Promise<Ready> {
  const [equipment, view] = await Promise.all([load(progress), openView("clean")]);
  const first = new CanvasCamera(view);
  const { story, reader, model } = equipment;
  return { room: new Room({ story, reader, model, camera: first, cameraName: "clean" }), equipment, first };
}

function Running({ room, equipment, first }: Ready) {
  const snapshot = useSyncExternalStore(room.subscribe, () => room.snapshot);
  const [camera, setCamera] = useState(first);
  useEffect(() => {
    void room.start();
    return () => room.stop();
  }, [room]);

  const latest = snapshot.incidents[0];

  async function change(id: string) {
    const next = new CanvasCamera(await openView(id));
    setCamera(next);
    await room.use(next, id);
  }

  return (
    <div className="page space-y-4 pb-16">
      <Plate snapshot={snapshot} />
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-[1fr_1fr_18rem]">
        <CameraPanel snapshot={snapshot} canvas={camera.canvas} views={VIEWS} onView={(id) => void change(id)} />
        <ScreenPanel snapshot={snapshot} />
        <div className="md:col-span-2 lg:col-span-1 lg:contents">
          <Attacks room={room} snapshot={snapshot} />
        </div>
      </div>
      <Trend moments={snapshot.moments} />
      <div className="grid gap-4 lg:grid-cols-[3fr_2fr]">
        <Report incident={latest} report={latest && equipment.reports[latest.facts.verdict]} note={PREPARED}
          empty="No alarm yet. Press “Hack the screen”, and a report with the next steps appears here." />
        <Log log={snapshot.log} broken={snapshot.broken} onForge={() => void room.forge()} />
      </div>
      <div className="grid items-start gap-4 lg:grid-cols-[3fr_2fr]">
        <OwnGauge reader={equipment.reader} />
        <Ask />
      </div>
      <p className="max-w-prose text-sm">
        What is real here: the sensor values are a <a href={HAI}>recording of a test plant in South Korea</a>, with a real attack in it, and both
        neural networks run in your browser. What is made up: the gauge picture is drawn, because the recording has no video. “Hack the
        screen” changes only this page.
      </p>
    </div>
  );
}

function App() {
  const [share, setShare] = useState(0);
  const [ready, setReady] = useState<Ready | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let on = true;
    setFailed(false);
    prepare((s) => on && setShare(s)).then((r) => on && setReady(r), (error: unknown) => {
      console.error(error);
      if (on) setFailed(true);
    });
    return () => {
      on = false;
    };
  }, [attempt]);

  return (
    <>
      <header className="page flex items-center justify-between gap-4 py-4">
        <a href="index.html" className="text-lg font-bold no-underline">GaugeWitness</a>
        <a href="index.html#how">How it works</a>
      </header>
      <main>
        {ready ? (
          <Running {...ready} />
        ) : (
          <div className="page py-16" role="status">
            {failed ? (
              <>
                <h1 className="text-2xl">The control room could not start.</h1>
                <p className="mt-2 max-w-prose">Check your connection. Very old browsers cannot run the neural networks.</p>
                <button type="button" className="button mt-5" onClick={() => setAttempt(attempt + 1)}>Start again</button>
              </>
            ) : (
              <>
                <h1 className="text-2xl">Loading two neural networks into your browser</h1>
                <div className="mt-5 h-4 max-w-md overflow-hidden rounded-md bg-foam-deep">
                  <div className="h-full bg-bottle" style={{ width: `${Math.round(share * 100)}%` }} />
                </div>
                <p className="mt-2 text-moss">They read the gauge and check the plant on your device, not on a server.</p>
              </>
            )}
          </div>
        )}
      </main>
    </>
  );
}

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
