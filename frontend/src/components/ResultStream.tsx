import type { StreamEvent } from "../types";

interface Props {
  events: StreamEvent[];
  connecting: boolean;
}

export function ResultStream({ events, connecting }: Props) {
  if (!events.length && !connecting) {
    return <div className="results muted">Submit code to see verdicts here.</div>;
  }
  return (
    <div className="results">
      {connecting && <div className="row muted">Connecting…</div>}
      {events.map((ev, i) => (
        <div className="row" key={i}>
          <span className="muted">[{ev.event}]</span>
          {ev.event === "test_started" && (
            <span>
              Running test {ev.index} / {ev.of}
            </span>
          )}
          {ev.event === "test_finished" && (
            <>
              <span>Test {ev.index} / {ev.of}</span>
              <span className={`verdict ${ev.verdict}`}>{ev.verdict}</span>
              {typeof ev.runtime_ms === "number" && (
                <span className="muted">{ev.runtime_ms} ms</span>
              )}
            </>
          )}
          {ev.event === "completed" && (
            <>
              <span className={`verdict ${ev.verdict}`}>{ev.verdict}</span>
              <span className="muted">score: {ev.score}</span>
              {typeof ev.passed === "number" && (
                <span className="muted">{ev.passed} / {ev.of} passed</span>
              )}
            </>
          )}
          {ev.event === "compiling" && <span>Compiling…</span>}
          {ev.event === "connected" && (
            <span className="muted">submission #{ev.submission_id}</span>
          )}
        </div>
      ))}
    </div>
  );
}
