import type { ReactNode } from "react";
import { ADVISORY, HAI, PAPER, REPO } from "../links";
import { Scene } from "./hero";
import { HiddenChart } from "./hidden";
import { Results } from "./results";
import { Workflow } from "./workflow";

const ROOM = "room.html";

function Section({ id, title, children }: { id?: string; title: string; children: ReactNode }) {
  return (
    <section id={id} className="page scroll-mt-4 py-12 sm:py-16">
      <h2 className="max-w-3xl text-3xl sm:text-4xl">{title}</h2>
      {children}
    </section>
  );
}

const HELPS = [
  ["Plant operators", "They see at once that a number cannot be true, and which side to trust, before the pressure becomes dangerous."],
  ["Security teams", "They get proof from outside the hacked network, and a log that shows if somebody changed it afterwards."],
  ["Water works and small factories", "They often have old controllers that cannot be patched. A camera can be added without touching them."],
] as const;

const OTHERS = [
  ["Watching the network traffic", "Finds strange connections. A false number inside a normal message looks normal."],
  ["Looking for odd sensor values", "Learns what is usual, but learns it from the same numbers that the hacker can change."],
  ["Reading gauges by camera", "Exists for old gauges without a cable. The reading is not compared with what the screen says."],
  ["Cameras that check robots", "The closest research we found (ViSTR-GP, 2025). It watches how a robot arm moves, not gauges."],
] as const;

const LIMITS = [
  ["The whole chain was tested in a simulation.", "The sensor values are recordings of a real test plant with real attacks. The recording has no video, so the gauge pictures are drawn. Nobody has run this in a real plant yet."],
  ["It protects only what has a gauge.", "A value without a needle on site has no second witness."],
  ["Glare, dirt and a bad angle cost accuracy.", "When the network is not sure, it says “not readable” instead of guessing. After half a minute without a reading, the plant gets a warning."],
  ["A camera seen from the side reads slightly wrong.", "The needle sits a little above the dial. One comparison after mounting removes most of this error."],
  ["It does not stop an attack.", "It tells people the truth early. What they do next is their decision."],
] as const;

export function Landing() {
  return (
    <>
      <header className="page flex flex-wrap items-center justify-between gap-x-6 gap-y-2 py-4">
        <span className="text-lg font-bold">GaugeWitness</span>
        <nav aria-label="Main" className="flex flex-wrap gap-x-5 gap-y-1">
          <a href="#how">How it works</a>
          <a href="#results">Results</a>
          <a href="#paper">Paper</a>
          <a href={REPO}>Code</a>
        </nav>
      </header>
      <main>
        <div className="page pb-10 pt-6 sm:pt-10">
          <h1 className="text-4xl sm:text-6xl">
            Hackers can fake the screen. <br className="hidden sm:block" />
            They can’t fake the needle.
          </h1>
          <div className="mt-6 grid gap-6 lg:grid-cols-[3fr_2fr] lg:items-end">
            <p className="max-w-2xl text-lg sm:text-xl">
              GaugeWitness points a cheap camera at the real gauge in a plant and compares it with the number on the control screen. If the two
              disagree, it raises an alarm within seconds and says which one to trust.
            </p>
            <p className="flex flex-wrap gap-3 lg:justify-end">
              <a href={ROOM} className="button text-lg">Open the control room</a>
              <a href="#film" className="button-quiet text-lg">Watch the film</a>
            </p>
          </div>
          <div className="mt-8 sm:mt-10"><Scene /></div>
        </div>

        <Section title="People run plants by numbers. Numbers can be changed.">
          <div className="mt-6 grid gap-8 lg:grid-cols-2 lg:items-start">
            <div className="space-y-4 text-lg">
              <p>
                In 2026 the FBI and CISA <a href={ADVISORY}>warned</a> that hackers are inside the controllers of water works and energy sites in the
                United States, and that they changed what operators see on their screens.
              </p>
              <p>
                The chart shows such a lie in a test plant in South Korea. For two and a half minutes the screen says that nothing happens. When the
                hiding stops, the number leaps by a third.
              </p>
              <p>
                We looked for the true pressure of those minutes in the recording. It is nowhere: the controller’s copy and the turbine’s value told
                the same lie. The only thing in the building that knew was the needle.
              </p>
            </div>
            <HiddenChart />
          </div>
        </Section>

        <Section id="film" title="One minute in the control room">
          <video className="mt-6 w-full rounded-md bg-bottle" controls preload="none" poster="film.webp" width={1280} height={720}>
            <source src="film.mp4" type="video/mp4" />
            <track kind="captions" src="film.vtt" srcLang="en" label="English" default />
          </video>
        </Section>

        <Section id="how" title="Three witnesses for every number">
          <p className="mt-4 max-w-2xl text-lg">
            A hacker can change one number easily. It is much harder to change the needle on the wall and all other sensors so that everything still
            fits together.
          </p>
          <Workflow />
        </Section>

        <Results />

        <Section title="Who it helps">
          <dl className="mt-6 grid gap-x-10 gap-y-6 lg:grid-cols-3">
            {HELPS.map(([who, how]) => (
              <div key={who} className="border-t-4 border-bottle pt-3">
                <dt className="text-xl font-bold">{who}</dt>
                <dd className="mt-1">{how}</dd>
              </div>
            ))}
          </dl>
        </Section>

        <Section title="What is different about it">
          <p className="mt-4 max-w-2xl text-lg">
            We searched research papers and GitHub for a tool that checks a control screen against its gauges with a camera, and did not find one. This
            is what exists:
          </p>
          <dl className="mt-6 max-w-4xl divide-y divide-line">
            {OTHERS.map(([what, why]) => (
              <div key={what} className="grid gap-x-8 py-3 sm:grid-cols-[2fr_3fr]">
                <dt className="font-bold">{what}</dt>
                <dd>{why}</dd>
              </div>
            ))}
            <div className="grid gap-x-8 py-3 sm:grid-cols-[2fr_3fr]">
              <dt className="font-bold">GaugeWitness</dt>
              <dd>Compares the screen with a witness that has no cable to it, asks the other sensors who is right, and explains the alarm with official advice.</dd>
            </div>
          </dl>
        </Section>

        <Section title="What it cannot do">
          <ul className="mt-6 grid gap-x-10 gap-y-5 md:grid-cols-2">
            {LIMITS.map(([what, why]) => (
              <li key={what}><strong>{what}</strong> {why}</li>
            ))}
          </ul>
        </Section>

        <Section id="paper" title="The paper and the code">
          <p className="mt-4 max-w-2xl text-lg">
            The paper describes the idea, the method and every measurement. It is written in the IEEE format and has not been reviewed or published.
            All numbers on this page come from scripts in the code, and you can run them again.
          </p>
          <p className="mt-6 flex flex-wrap gap-3">
            <a className="button" href={PAPER}>Read the paper</a>
            <a className="button-quiet" href={REPO}>See the code</a>
          </p>
        </Section>
      </main>
      <footer className="mt-8 bg-bottle py-10 text-glow [&_a]:text-white">
        <div className="page space-y-3 text-sm">
          <p className="text-base text-white">GaugeWitness by Damodhar Giddaluru</p>
          <p className="max-w-3xl">
            Sensor recordings: <a href={HAI}>HAI data set</a> (CC BY 4.0). Advice: FBI and CISA advisory AA26-097A, NIST SP 800-82 Rev. 3, MITRE
            ATT&amp;CK for ICS. © 2026 The MITRE Corporation. This work is reproduced and distributed with the permission of The MITRE Corporation.
            None of these organisations took part in this project or endorses it.
          </p>
        </div>
      </footer>
    </>
  );
}
