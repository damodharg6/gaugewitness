/** The chapters of the page and the pressure at which the needle stands while each is read. */
export const CHAPTERS = [
  { id: "start", bar: 1.14, name: "Start" },
  { id: "lie", bar: 1.28, name: "The lie" },
  { id: "film", bar: 1.42, name: "Film" },
  { id: "how", bar: 1.55, name: "Three witnesses" },
  { id: "results", bar: 1.7, name: "Results" },
  { id: "who", bar: 1.84, name: "Who it helps" },
  { id: "new", bar: 1.97, name: "What is new" },
  { id: "limits", bar: 2.1, name: "Limits" },
  { id: "paper", bar: 2.24, name: "Paper and code" },
] as const;

export type ChapterId = (typeof CHAPTERS)[number]["id"];
