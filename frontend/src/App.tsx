import { useEffect, useState } from "react";
import { Editor } from "./components/Editor";
import { ProblemList } from "./components/ProblemList";
import { ResultStream } from "./components/ResultStream";
import {
  createSubmission,
  getProblem,
  openSubmissionStream,
} from "./api/client";
import type { Language, ProblemDetail, StreamEvent } from "./types";

const STARTER: Record<Language, string> = {
  python: "n = int(input())\nprint(n * 2)\n",
  node: "const n = parseInt(require('fs').readFileSync(0, 'utf8'), 10);\nconsole.log(n * 2);\n",
  cpp: "#include <bits/stdc++.h>\nusing namespace std;\nint main(){ long n; cin>>n; cout<<n*2<<endl; }\n",
};

export function App() {
  const [slug, setSlug] = useState<string | null>(null);
  const [problem, setProblem] = useState<ProblemDetail | null>(null);
  const [language, setLanguage] = useState<Language>("python");
  const [source, setSource] = useState<string>(STARTER.python);
  const [submitting, setSubmitting] = useState(false);
  const [events, setEvents] = useState<StreamEvent[]>([]);
  const [connecting, setConnecting] = useState(false);

  useEffect(() => {
    if (!slug) return;
    getProblem(slug).then(setProblem).catch(console.error);
  }, [slug]);

  useEffect(() => {
    setSource(STARTER[language]);
  }, [language]);

  async function submit() {
    if (!problem) return;
    setSubmitting(true);
    setEvents([]);
    try {
      const sub = await createSubmission({
        problem: problem.id,
        language,
        source,
      });
      setConnecting(true);
      const sock = openSubmissionStream(sub.id);
      sock.onmessage = (msg) => {
        try {
          const ev = JSON.parse(msg.data) as StreamEvent;
          setEvents((prev) => [...prev, ev]);
          if (ev.event === "connected") setConnecting(false);
          if (ev.event === "completed") sock.close();
        } catch (e) {
          console.error("ws parse", e);
        }
      };
      sock.onerror = () => setConnecting(false);
      sock.onclose = () => setConnecting(false);
    } catch (e) {
      setEvents([
        {
          event: "completed",
          verdict: "INTERNAL_ERROR",
          score: 0,
        },
      ]);
      console.error(e);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="layout">
      <ProblemList selectedSlug={slug} onSelect={setSlug} />
      <main className="workspace">
        <div>
          <div className="problem-header">
            {problem ? (
              <>
                <h2>{problem.title}</h2>
                <span className="pill">{problem.difficulty}</span>
                <span className="pill">{problem.time_limit_ms} ms</span>
                <span className="pill">{problem.memory_limit_mb} MB</span>
              </>
            ) : (
              <h2 className="muted">Pick a problem ↑</h2>
            )}
          </div>
          {problem && (
            <div className="statement">
              <pre>{problem.statement}</pre>
            </div>
          )}
          <div className="toolbar">
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value as Language)}
            >
              <option value="python">Python 3.11</option>
              <option value="node">Node.js 20</option>
              <option value="cpp">C++ 20</option>
            </select>
            <button
              className="primary"
              disabled={submitting || !problem}
              onClick={submit}
            >
              {submitting ? "Submitting…" : "Submit"}
            </button>
          </div>
        </div>
        <div className="editor-pane">
          <Editor language={language} value={source} onChange={setSource} />
        </div>
        <ResultStream events={events} connecting={connecting} />
      </main>
    </div>
  );
}
