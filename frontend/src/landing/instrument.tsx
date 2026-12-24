import type { RefObject } from "react";
import { at, CALM, Dial } from "./dial";
import { CHAPTERS } from "./story";

interface Props {
  needle: RefObject<SVGGElement | null>;
  tip: RefObject<SVGGElement | null>;
  gap: RefObject<SVGPathElement | null>;
  words: RefObject<HTMLSpanElement | null>;
  chapter: number;
}

/** The gauge and the control screen under it. They stay in view while the story scrolls by. */
export function Instrument({ needle, tip, gap, words, chapter }: Props) {
  const lying = chapter > 0;
  const id = CHAPTERS[chapter]!.id;
  const shown = { ghost: lying, gap: lying, marks: id === "how" || id === "results", band: id === "how" };
  return (
    <div className="instrument">
      <div className="gauge">
        <Dial needle={needle} tip={tip} gap={gap} shown={shown} />
        <nav aria-label="Chapters" className="hidden lg:block">
          {CHAPTERS.map((c, i) => {
            const [x, y] = at(c.bar, 106);
            return (
              <a key={c.id} href={`#${c.id}`} aria-current={i === chapter ? "true" : undefined} className="mark"
                style={{ left: `${x / 2}%`, top: `${y / 2}%`, translate: x < 112 ? "-30% -100%" : "0 -50%" }}>
                {c.name}
              </a>
            );
          })}
        </nav>
      </div>
      <div className="monitor" role="group" aria-label={`Control screen: always ${CALM} bar`}>
        <p className="flex justify-between gap-3 text-sm text-glow"><span>Control screen</span><span>Normal</span></p>
        <p className="text-3xl leading-tight text-white sm:text-4xl xl:text-5xl">{CALM} <span className="text-lg">bar</span></p>
        <p className={`strip ${lying ? "bg-signal" : "bg-moss"}`}>
          The needle says <span ref={words}>{CALM}</span> bar
        </p>
      </div>
    </div>
  );
}
