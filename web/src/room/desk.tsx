import { useState } from "react";
import type { Fault, Lie } from "../core/tamper";
import type { Room, Snapshot } from "./room";

const LIES: Record<Lie, [name: string, what: string]> = {
  freeze: ["Freeze it", "The number stops. Behind it, the pressure climbs as in the real attack of 12 August 2022."],
  replay: ["Play old values", "The last calm minutes are shown again while the pressure climbs."],
  shift: ["Show 0.3 bar less", "The number still moves, but it is always too low."],
  drift: ["Drift away slowly", "The number leaves the truth by 0.1 bar a minute."],
  scale: ["Show only 80 %", "Every value is a fifth too small."],
};

const FAULTS: Record<Fault, [name: string, what: string]> = {
  old_film: ["Play an old film", "The camera sees yesterday’s needle while the real pressure climbs."],
  still: ["Freeze its picture", "The same picture arrives again and again."],
  covered: ["Cover the lens", "Something hangs in front of the camera."],
};

const isLie = (trick: Lie | Fault): trick is Lie => trick in LIES;

function Keys<T extends string | number>({ title, name, value, options, disabled = false, onChange }: {
  title: string; name: string; value: T; options: readonly (readonly [T, string])[]; disabled?: boolean; onChange: (value: T) => void;
}) {
  return (
    <fieldset disabled={disabled} className="min-w-0">
      <legend className="mb-2 text-sm">{title}</legend>
      <div className="keys">
        {options.map(([id, text]) => (
          <label key={id} className="key">
            <input type="radio" className="sr-only" name={name} checked={value === id} onChange={() => onChange(id)} />
            {text}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

const named = <K extends string>(from: Record<K, [string, string]>) =>
  Object.entries(from).map(([id, text]) => [id as K, (text as [string, string])[0]] as const);

/** The desk under the wall. Here the visitor is the attacker. */
export function Desk({ room, snapshot, views, onView }: {
  room: Room; snapshot: Snapshot; views: readonly (readonly [string, string])[]; onView: (id: string) => void;
}) {
  const [chosen, setChosen] = useState<Lie | Fault>("freeze");
  const running = snapshot.attack !== null || snapshot.fault !== null;
  const ready = snapshot.phase === "running";
  const trick = snapshot.fault ?? snapshot.attack ?? chosen;
  const pick = { name: "trick", value: trick, disabled: running || !ready, onChange: setChosen };
  let label = isLie(trick) ? "Hack the screen" : "Fool the camera";
  if (running) label = "Stop the attack";
  return (
    <section className="desk" aria-labelledby="desk-title">
      <h2 id="desk-title" className="sr-only">You are the attacker</h2>
      <div className="flex items-center gap-5 lg:flex-col lg:gap-3">
        <div className="mushroom shrink-0">
          <button type="button" disabled={!ready} aria-pressed={running} aria-labelledby="mushroom-label"
            onClick={() => (running ? room.heal() : isLie(trick) ? room.attack(trick) : room.break(trick))} />
        </div>
        <p id="mushroom-label" className="text-2xl font-bold leading-tight lg:text-lg">{label}</p>
      </div>
      <div className="space-y-5">
        <div className="flex flex-wrap gap-x-8 gap-y-5">
          <Keys {...pick} title="Make the screen lie" options={named(LIES)} />
          <Keys {...pick} title="Or fool the camera" options={named(FAULTS)} />
        </div>
        <p className="min-h-12 sm:min-h-6">{isLie(trick) ? LIES[trick][1] : FAULTS[trick][1]}</p>
        <div className="flex flex-wrap gap-x-8 gap-y-5">
          <Keys title="Where the camera hangs" name="view" value={snapshot.camera} options={views} disabled={running} onChange={onView} />
          <Keys title="Speed" name="speed" value={snapshot.speed} options={[[1, "Real time"], [3, "3 times faster"]]} onChange={(v) => room.setSpeed(v)} />
        </div>
      </div>
    </section>
  );
}
