// Word search (BM25) in the safety advice, as in `domain/words.py`.

const STOP = new Set(
  ("a an and any are as at be been by can could do does for from had has have how i if in into is it its may me " +
    "my no not of on or our should so that the their them then there these they this to was we were what when " +
    "where which who why will with would you your").split(" "),
);
const K = 1.2;
const B = 0.75;
const ENDINGS = [
  ["ies", "y", 3],
  ["sses", "ss", 2],
  ["ing", "", 4],
  ["ed", "", 4],
  ["s", "", 3],
] as const;

function stem(word: string): string {
  for (const [end, added, rest] of ENDINGS)
    if (word.endsWith(end) && word.length - end.length >= rest && !word.endsWith("ss"))
      return word.slice(0, -end.length) + added;
  return word;
}

export const words = (text: string): string[] =>
  (text.toLowerCase().match(/[a-z0-9]+(?:\.[0-9]+)*/g) ?? []).filter((w) => !STOP.has(w)).map(stem);

export class WordSearch {
  private readonly lengths: number[] = [];
  private readonly usual: number;
  private readonly places = new Map<string, [number, number][]>();

  constructor(texts: readonly string[]) {
    texts.forEach((text, number) => {
      const counts = new Map<string, number>();
      for (const word of words(text)) counts.set(word, (counts.get(word) ?? 0) + 1);
      this.lengths.push([...counts.values()].reduce((a, b) => a + b, 0));
      for (const [word, times] of counts) {
        const list = this.places.get(word) ?? [];
        list.push([number, times]);
        this.places.set(word, list);
      }
    });
    this.usual = this.lengths.reduce((a, b) => a + b, 0) / Math.max(1, this.lengths.length);
  }

  /** Positions of the best texts, best first. */
  best(question: string, count: number): number[] {
    const scores = new Map<number, number>();
    const total = this.lengths.length;
    for (const word of new Set(words(question))) {
      const found = this.places.get(word) ?? [];
      const rare = Math.log(1 + (total - found.length + 0.5) / (found.length + 0.5));
      for (const [number, times] of found) {
        const size = 1 - B + (B * this.lengths[number]!) / this.usual;
        scores.set(number, (scores.get(number) ?? 0) + (rare * times * (K + 1)) / (times + K * size));
      }
    }
    return [...scores].sort((a, b) => b[1] - a[1] || a[0] - b[0]).slice(0, count).map(([number]) => number);
  }
}
