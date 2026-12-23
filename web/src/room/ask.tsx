import { useState, type FormEvent } from "react";
import type { Source } from "../core/report";
import { WordSearch } from "../core/words";

const EXAMPLES = ["default passwords", "backups of PLC programs", "manipulation of view"];

interface Library {
  passages: Source[];
  search: WordSearch;
}

let library: Promise<Library> | null = null;
function open(): Promise<Library> {
  library ??= fetch("live/passages.json").then(async (answer) => {
    if (!answer.ok) throw new Error(String(answer.status));
    const passages = (await answer.json()) as Source[];
    return { passages, search: new WordSearch(passages.map((p) => `${p.title}. ${p.text}`)) };
  });
  library.catch(() => (library = null));
  return library;
}

/** Looks up the official advice, without a language model. */
export function Ask() {
  const [text, setText] = useState("");
  const [state, setState] = useState<{ asked: string; found: Source[] } | "busy" | "failed" | null>(null);

  async function ask(question: string) {
    if (!question.trim()) return;
    setText(question);
    setState("busy");
    try {
      const { passages, search } = await open();
      setState({ asked: question, found: search.best(question, 3).map((i) => passages[i]!) });
    } catch {
      setState("failed");
    }
  }

  return (
    <section className="panel" aria-labelledby="ask-title">
      <h2 id="ask-title" className="text-lg">Look something up</h2>
      <p className="mt-1 text-moss">1,122 passages of official advice from the FBI, CISA, NIST and MITRE.</p>
      <form className="mt-3 flex flex-wrap gap-2" onSubmit={(e: FormEvent) => { e.preventDefault(); void ask(text); }}>
        <label className="min-w-0 flex-1 basis-56">
          <span className="sr-only">Words to look for</span>
          <input className="field w-full" value={text} maxLength={200} placeholder="Words to look for" onChange={(e) => setText(e.target.value)} />
        </label>
        <button type="submit" className="button">Search</button>
      </form>
      <p className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm">
        {EXAMPLES.map((e) => (
          <button key={e} type="button" className="min-h-8 underline underline-offset-4" onClick={() => void ask(e)}>{e}</button>
        ))}
      </p>
      <div aria-live="polite">
        {state === "busy" && <p className="mt-3">Searching…</p>}
        {state === "failed" && <p className="mt-3">The advice could not be loaded. Check your connection and search again.</p>}
        {state && typeof state === "object" && (
          <>
            {state.found.length === 0 && <p className="mt-3">Nothing about “{state.asked}”. Try the words an engineer would use.</p>}
            <ul className="mt-3 space-y-4">
              {state.found.map((p) => (
                <li key={p.url + p.text.slice(0, 40)}>
                  <a href={p.url} target="_blank" rel="noreferrer" className="font-bold">{p.source}, {p.title}</a>
                  <p className="mt-1 line-clamp-5 text-sm">{p.text}</p>
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </section>
  );
}
