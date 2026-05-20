import type {
  ProblemDetail,
  ProblemSummary,
  SubmissionResponse,
  Language,
} from "../types";

const API_BASE = (import.meta as ImportMeta & { env?: { VITE_API_BASE?: string } })
  .env?.VITE_API_BASE ?? "/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!resp.ok) {
    const body = await resp.text();
    throw new Error(`${resp.status} ${resp.statusText} — ${body}`);
  }
  return resp.json() as Promise<T>;
}

interface Paginated<T> { results: T[]; count: number; }

export async function listProblems(): Promise<ProblemSummary[]> {
  const data = await request<Paginated<ProblemSummary> | ProblemSummary[]>("/problems/");
  return Array.isArray(data) ? data : data.results;
}

export function getProblem(slug: string): Promise<ProblemDetail> {
  return request<ProblemDetail>(`/problems/${slug}/`);
}

export function createSubmission(input: {
  problem: number;
  language: Language;
  source: string;
}): Promise<SubmissionResponse> {
  return request<SubmissionResponse>("/submissions/", {
    method: "POST",
    body: JSON.stringify(input),
  });
}

export function openSubmissionStream(submissionId: number): WebSocket {
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  return new WebSocket(`${proto}://${window.location.host}/ws/submissions/${submissionId}/`);
}
