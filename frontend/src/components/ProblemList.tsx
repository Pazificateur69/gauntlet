import { useEffect, useState } from "react";
import { listProblems } from "../api/client";
import type { ProblemSummary } from "../types";

interface Props {
  selectedSlug: string | null;
  onSelect: (slug: string) => void;
}

export function ProblemList({ selectedSlug, onSelect }: Props) {
  const [problems, setProblems] = useState<ProblemSummary[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listProblems()
      .then((p) => {
        setProblems(p);
        if (!selectedSlug && p[0]) onSelect(p[0].slug);
      })
      .catch((e) => setError(String(e)));
  }, [onSelect, selectedSlug]);

  return (
    <aside className="sidebar">
      <h1>Gauntlet</h1>
      <span className="tag">secure online judge</span>
      {error && <p className="muted">{error}</p>}
      {problems.map((p) => (
        <div
          key={p.id}
          className={`problem-item ${selectedSlug === p.slug ? "active" : ""}`}
          onClick={() => onSelect(p.slug)}
        >
          <div className="title">{p.title}</div>
          <div className="meta">
            {p.difficulty} · {p.time_limit_ms} ms · {p.memory_limit_mb} MB
          </div>
        </div>
      ))}
    </aside>
  );
}
