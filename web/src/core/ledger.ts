// A log that shows if somebody changed it later, as in `domain/ledger.py`: each entry holds the fingerprint
// of the entry before it.

export interface Entry {
  number: number;
  body: Record<string, unknown>;
  before: string;
  mark: string;
}

const FIRST = "0".repeat(64);

export async function fingerprint(number: number, before: string, body: Record<string, unknown>): Promise<string> {
  const sorted = Object.fromEntries(Object.entries(body).sort(([a], [b]) => (a < b ? -1 : 1)));
  const text = new TextEncoder().encode(`${number}\n${before}\n${JSON.stringify(sorted)}`);
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", text));
  return Array.from(hash, (b) => b.toString(16).padStart(2, "0")).join("");
}

export async function following(last: Entry | undefined, body: Record<string, unknown>): Promise<Entry> {
  const number = last ? last.number + 1 : 1;
  const before = last ? last.mark : FIRST;
  return { number, body, before, mark: await fingerprint(number, before, body) };
}

/** The number of the first entry that does not fit, or null if the log is whole. */
export async function firstBroken(entries: readonly Entry[]): Promise<number | null> {
  let number = 1;
  let before = FIRST;
  for (const entry of entries) {
    const mark = await fingerprint(entry.number, entry.before, entry.body);
    if (entry.number !== number || entry.before !== before || entry.mark !== mark) return number;
    number++;
    before = entry.mark;
  }
  return null;
}
