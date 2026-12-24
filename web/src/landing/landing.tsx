import { useRef, type ReactNode } from "react";
import { ADVISORY, HAI, PAPER, REPO } from "../links";
import { Flow } from "./flow";
import { HiddenChart } from "./hidden";
import { Instrument } from "./instrument";
import { Results } from "./results";
import { CHAPTERS, type ChapterId } from "./story";
import { useNeedle } from "./use-needle";

const ROOM = "room.html";

function Chapter({ id, title, children }: { id: ChapterId; title?: string; children: ReactNode }) {
  const { bar } = CHAPTERS.find((c) => c.id === id)!;
  return (
    <section id={id} data-bar={bar} className="chapter">
      <span aria-hidden="true" className="chapter-bar">{bar.toFixed(2)}</span>
      {title && <h2 className="text-3xl xl:text-4xl">{title}</h2>}
      {children}
    </section>
  );
}

const HELPS = [
  ["Plant operators", "see at once that a number cannot be true, and often also which side to trust, before the pressure becomes dangerous."],
  ["Security teams", "get proof from outside the hacked network, and a log that shows if somebody changed it afterwards."],
  ["Water works and small factories", "often have old controllers that nobody can patch. A camera can be added without touching them."],
] as const;

const OTHERS = [
  ["Watching the network traffic", "finds strange connections. A false number inside a normal message looks normal."],
  ["Looking for odd sensor values", "learns what is usual, but learns it from the same numbers that the hacker can change."],
  ["Reading gauges by camera", "exists for old gauges without a cable. The reading is not compared with what the screen says."],
  ["Cameras that check robots", "are the closest research we found (ViSTR-GP, 2025). They watch how a robot arm moves, not gauges."],
] as const;

const LIMITS = [
  ["The whole chain was tested in a simulation.", "The sensor values are recordings of a real test plant with real attacks. The recording has no video, so the gauge pictures are drawn. Nobody has run this in a real plant yet."],
  ["It protects only what has a gauge.", "A value without a needle on site has no second witness."],
  ["Glare, dirt and a bad angle cost accuracy.", "When the network is not sure, it says “not readable” instead of guessing. After half a minute without a reading, the plant gets a warning."],
  ["A camera seen from the side reads slightly wrong.", "The needle sits a little above the dial. One comparison after mounting removes most of this error."],
  ["It cannot always name the liar.", "The alarm itself is sure. During a real attack the other sensors are sometimes confused, and then somebody has to look at the gauge."],
  ["It does not stop an attack.", "It tells people the truth early. What they do next is their decision."],
] as const;

export function Landing() {
  const story = useRef<HTMLDivElement>(null);
  const needle = useNeedle(story);
  return (
    <>
      <main className="witness">
        <Instrument {...needle} />
        <div ref={story} className="story">
          <Chapter id="start">
            <p className="text-lg font-bold">GaugeWitness</p>
            <h1 className="mt-6 text-4xl sm:text-5xl xl:text-6xl">Hackers can fake the screen. They can’t fake the needle.</h1>
            <p className="mt-6 text-lg xl:text-xl">
              GaugeWitness points a cheap camera at the real gauge in a plant and compares it with the number on the control screen. If the two
              disagree, it raises an alarm within seconds and says which one to trust.
            </p>
            <p className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-3 text-lg">
              <a href={ROOM} className="button">Open the control room</a>
              <a href="#film">Watch the film</a>
            </p>
            <p className="mt-10 max-w-md text-moss">Scroll down and keep an eye on both instruments. Only one of them is honest.</p>
          </Chapter>

          <Chapter id="lie" title="People run plants by numbers. Numbers can be changed.">
            <p>
              In 2026 the FBI and CISA <a href={ADVISORY}>warned</a> that hackers are inside the controllers of water works and energy sites in the
              United States, and that they changed what operators see on their screens.
            </p>
            <p>
              The chart shows such a lie in a test plant in South Korea. For two and a half minutes the screen says that nothing happens. When the
              hiding stops, the number leaps by a third.
            </p>
            <HiddenChart />
            <p>
              We looked for the true pressure of those minutes in the recording. It is nowhere: the controller’s copy and the turbine’s value told
              the same lie. The only thing in the building that knew was the needle.
            </p>
          </Chapter>

          <Chapter id="film" title="One minute in the control room">
            <video className="w-full bg-bottle" controls preload="none" poster="film.jpg" width={1280} height={720}>
              <source src="film.mp4" type="video/mp4" />
              <track kind="captions" src="film.vtt" srcLang="en" label="English" default />
            </video>
          </Chapter>

          <Chapter id="how" title="Three witnesses for every number">
            <p>
              A hacker can change one number easily. It is much harder to change the needle on the wall and all other sensors so that everything
              still fits together.
            </p>
            <p>
              On the gauge you see what the vision transformer marks in the camera picture: the centre, the tip of the needle and five places on the
              scale. The green band is the pressure that would fit the other sensors.
            </p>
            <Flow />
          </Chapter>

          <Chapter id="results" title="How well it works"><Results /></Chapter>

          <Chapter id="who" title="Who it helps">
            {HELPS.map(([who, how]) => <p key={who}><strong>{who}</strong> {how}</p>)}
          </Chapter>

          <Chapter id="new" title="What is different about it">
            <p>
              We searched research papers and GitHub for a tool that checks a control screen against its gauges with a camera, and did not find one.
              This is what exists:
            </p>
            <ul className="space-y-3">
              {OTHERS.map(([what, why]) => <li key={what}><strong>{what}</strong> {why}</li>)}
            </ul>
            <p className="border-l-6 border-signal pl-4">
              GaugeWitness compares the screen with a witness that has no cable to it, asks the other sensors who is right, and explains the alarm
              with official advice.
            </p>
          </Chapter>

          <Chapter id="limits" title="What it cannot do">
            <ul className="space-y-4">
              {LIMITS.map(([what, why]) => <li key={what}><strong>{what}</strong> {why}</li>)}
            </ul>
          </Chapter>

          <Chapter id="paper" title="Hack the screen yourself">
            <p>
              The needle is in the red now, and the screen still says that all is well. In the control room you are the hacker: change the number,
              cover the lens, and see what the system notices.
            </p>
            <p><a href={ROOM} className="button text-lg">Open the control room</a></p>
            <h3 className="pt-6 text-2xl">The paper and the code</h3>
            <p>
              The <a href={PAPER}>paper</a> describes the idea, the method and every measurement. It is written in the IEEE format and has not been
              reviewed or published. All numbers on this page come from scripts in the <a href={REPO}>code</a>, and you can run them again.
            </p>
          </Chapter>
        </div>
      </main>
      <footer className="bg-bottle px-5 py-10 text-sm text-glow sm:px-10 [&_a]:text-white">
        <p className="text-base text-white">GaugeWitness by Giddaluru Damodhar</p>
        <p className="mt-3 max-w-4xl">
          Sensor recordings: <a href={HAI}>HAI data set</a> (CC BY 4.0). Advice: FBI and CISA advisory AA26-097A, NIST SP 800-82 Rev. 3, MITRE
          ATT&amp;CK for ICS. © 2026 The MITRE Corporation. This work is reproduced and distributed with the permission of The MITRE Corporation.
          None of these organisations took part in this project or endorses it.
        </p>
      </footer>
    </>
  );
}
