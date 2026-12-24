import { useEffect, useRef, useState, type RefObject } from "react";
import { CALM, turn } from "./dial";

/** The pressure at this point of the page: between two chapters it lies between their two values. */
export function pressureAt(line: number, middles: readonly number[], bars: readonly number[]): number {
  if (line <= middles[0]!) return bars[0]!;
  for (let i = 1; i < middles.length; i++) {
    const [a, b] = [middles[i - 1]!, middles[i]!];
    if (line <= b) return bars[i - 1]! + ((line - a) / Math.max(1, b - a)) * (bars[i]! - bars[i - 1]!);
  }
  return bars.at(-1)!;
}

/** Turns the needle while the page scrolls, and says which chapter is being read. */
export function useNeedle(story: RefObject<HTMLElement | null>) {
  const needle = useRef<SVGGElement>(null);
  const tip = useRef<SVGGElement>(null);
  const gap = useRef<SVGPathElement>(null);
  const words = useRef<HTMLSpanElement>(null);
  const [chapter, setChapter] = useState(0);
  useEffect(() => {
    let waiting = 0;
    const look = () => {
      waiting = 0;
      const parts = [...(story.current?.querySelectorAll<HTMLElement>("[data-bar]") ?? [])];
      if (parts.length === 0) return;
      const boxes = parts.map((p) => p.getBoundingClientRect());
      const line = innerHeight * 0.55;
      const middles = boxes.map((b) => Math.min(b.top + b.height / 2, b.top + innerHeight / 2));
      const bar = pressureAt(line, middles, parts.map((p) => Number(p.dataset["bar"])));
      const angle = `rotate(${turn(bar).toFixed(2)} 100 100)`;
      needle.current?.setAttribute("transform", angle);
      tip.current?.setAttribute("transform", angle);
      gap.current?.setAttribute("stroke-dasharray", `${Math.max(0, bar - CALM).toFixed(3)} 9`);
      if (words.current) words.current.textContent = bar.toFixed(2);
      setChapter(Math.max(0, boxes.findLastIndex((b) => b.top < line)));
    };
    const soon = () => {
      waiting ||= requestAnimationFrame(look);
    };
    look();
    addEventListener("scroll", soon, { passive: true });
    addEventListener("resize", soon);
    return () => {
      cancelAnimationFrame(waiting);
      removeEventListener("scroll", soon);
      removeEventListener("resize", soon);
    };
  }, [story]);
  return { needle, tip, gap, words, chapter };
}
