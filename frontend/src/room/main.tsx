import "../index.css";
import { StrictMode, useEffect, useState, useSyncExternalStore } from "react";
import { createRoot } from "react-dom/client";
import { HAI } from "../links";
import { Ask } from "./ask";
import { CanvasCamera, openView } from "./canvas-camera";
import { Desk } from "./desk";
import { load, type Equipment } from "./load";
import { OwnGauge } from "./own";
import { Log, Report } from "./papers";
import { Recorder, Values } from "./recorder";
import { Room } from "./room";
import { Board, GaugeOnPipe, PlantScreen } from "./wall";

const VIEWS = [["clean", "In front, clean"], ["side", "At the side"], ["dirty", "Behind dirty glass"]] as const;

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
    if (import.meta.env.DEV) Object.assign(window, { room }); // for film/record.mjs, not in the published page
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
    <>
      <Board snapshot={snapshot} name={<><a href="index.html" className="font-bold no-underline">GaugeWitness</a><a href="index.html#how">How it works</a></>} />
      <main>
        <div className="wall">
          <GaugeOnPipe snapshot={snapshot} canvas={camera.canvas} />
          <PlantScreen snapshot={snapshot} />
          <Recorder moments={snapshot.moments} />
        </div>
        <Desk room={room} snapshot={snapshot} views={VIEWS} onView={(id) => void change(id)} />
        <div className="desktop">
          <Report incident={latest} report={latest && equipment.reports[latest.facts.verdict]} note={PREPARED}
            empty="No alarm yet. Press the red button, and a report with the next steps appears here." />
          <Log log={snapshot.log} broken={snapshot.broken} onForge={() => void room.forge()} />
        </div>
        <div className="shelf">
          <OwnGauge reader={equipment.reader} />
          <Ask />
          <div className="space-y-4 lg:col-span-2">
            <p className="max-w-prose">
              What is real here: the sensor values are a <a href={HAI}>recording of a test plant in South Korea</a>, with a real attack in it, and
              both neural networks run in your browser. What is made up: the gauge picture is drawn, because the recording has no video. The red
              button changes only this page.
            </p>
            <Values moments={snapshot.moments} />
          </div>
        </div>
      </main>
    </>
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

  if (ready) return <Running {...ready} />;
  return (
    <main className="px-5 py-10 sm:px-10">
      <a href="index.html" className="font-bold no-underline">GaugeWitness</a>
      <div role="status" className="mt-16 max-w-xl">
        {failed ? (
          <>
            <h1 className="text-3xl">The control room could not start.</h1>
            <p className="mt-2">Check your connection. Very old browsers cannot run the neural networks.</p>
            <button type="button" className="button mt-5" onClick={() => setAttempt(attempt + 1)}>Start again</button>
          </>
        ) : (
          <>
            <h1 className="text-3xl">Loading two neural networks into your browser</h1>
            <div className="mt-6 h-5 border-3 border-bottle">
              <div className="h-full bg-signal" style={{ width: `${Math.round(share * 100)}%` }} />
            </div>
            <p className="mt-3">They read the gauge and check the plant on your device, not on a server.</p>
          </>
        )}
      </div>
    </main>
  );
}

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
