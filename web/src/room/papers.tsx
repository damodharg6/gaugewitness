import type { Entry } from "../core/ledger";
import { fill, type Prepared } from "../core/report";
import type { Incident } from "./room";

/** The report of the latest alarm. `empty` is shown before the first one. */
export function Report({ incident, report, empty, note }: {
  incident: Incident | undefined;
  report: Prepared | undefined;
  empty: string;
  note: (writtenBy: string) => string;
}) {
  if (!incident || !report)
    return (
      <section id="report" className="clipboard" aria-labelledby="report-title">
        <h2 id="report-title" className="text-xl">Report</h2>
        <p className="mt-2 max-w-prose text-moss">{incident ? "The report is being written." : empty}</p>
      </section>
    );
  const { facts } = incident;
  const say = (text: string) => fill(text, { ...facts, gauge: Number.isNaN(facts.gauge) ? facts.screen : facts.gauge });
  return (
    <section id="report" className="clipboard" aria-labelledby="report-title">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <h2 id="report-title" className="text-xl">Report on alarm {incident.number}</h2>
        <p className="text-sm text-moss">{incident.open ? "Still open" : "Closed, screen and gauge agree again"}</p>
      </div>
      <p className="mt-3 font-bold">{report.headline}</p>
      <p className="mt-2 max-w-prose">{say(report.what)}</p>
      <h3 className="mt-5 text-base">What to do now</h3>
      <ol className="mt-2 max-w-prose list-decimal space-y-3 pl-6">
        {report.steps.map((step) => {
          const source = report.sources[step.source - 1];
          return (
            <li key={step.text} className="pl-1">
              {say(step.text)}
              {source && (
                <details className="mt-1 text-sm">
                  <summary className="w-fit py-0.5 text-moss">Who says so: {source.source}, {source.title}</summary>
                  <blockquote className="mt-1 border-l-4 border-foam-deep pl-3">{source.text}</blockquote>
                  <a href={source.url} target="_blank" rel="noreferrer">Open the original</a>
                </details>
              )}
            </li>
          );
        })}
      </ol>
      <p className="mt-5 max-w-prose text-sm text-moss">
        {report.written_by === "rules" ? "This text comes from fixed rules." : note(report.written_by)}
      </p>
    </section>
  );
}

const EVENTS: Record<string, string> = {
  opened: "Alarm opened", renamed: "Alarm renamed", closed: "Alarm closed", report: "Report written", answered: "Answered",
};

/** The log in which every entry carries the fingerprint of the entry before it. */
export function Log({ log, broken, onForge }: { log: readonly Entry[]; broken: number | null; onForge?: () => void }) {
  return (
    <section className="logbook" aria-labelledby="log-title">
      <h2 id="log-title" className="text-xl">Log that cannot be changed secretly</h2>
      {log.length === 0 ? (
        <p className="mt-2 text-moss">Every alarm is written down here.</p>
      ) : (
        <>
          <ul className="mt-3 divide-y divide-line">
            {log.slice(-6).map((entry) => {
              const bad = broken !== null && entry.number >= broken;
              return (
                <li key={entry.number} className={`py-2 ${bad ? "text-signal" : ""}`}>
                  <span className="flex flex-wrap justify-between gap-x-4">
                    <span>{EVENTS[String(entry.body["event"])]}{entry.body["time"] ? ` at ${String(entry.body["time"])}` : ""}</span>
                    {typeof entry.body["gauge"] === "number" && (
                      <span className="tabular-nums">screen {String(entry.body["screen"])}, gauge {String(entry.body["gauge"])}</span>
                    )}
                  </span>
                  <span className="block truncate font-mono text-xs">fingerprint {entry.mark}</span>
                </li>
              );
            })}
          </ul>
          <p role="status" className="mt-3">
            {broken === null
              ? "Each fingerprint includes the one before it. The chain is whole."
              : `Found it: entry ${broken} was changed afterwards. Its fingerprint no longer fits.`}
          </p>
          {onForge && (
            <button type="button" className="button-quiet mt-3" disabled={broken !== null} onClick={onForge}>Falsify the log</button>
          )}
        </>
      )}
    </section>
  );
}
