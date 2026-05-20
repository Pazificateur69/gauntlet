export interface ProblemSummary {
  id: number;
  slug: string;
  title: string;
  difficulty: "easy" | "medium" | "hard";
  time_limit_ms: number;
  memory_limit_mb: number;
}

export interface SampleTest {
  id: number;
  input_data: string;
  expected_output: string;
  order: number;
}

export interface ProblemDetail extends ProblemSummary {
  statement: string;
  sample_tests: SampleTest[];
}

export type Language = "python" | "node" | "cpp";

export interface SubmissionResponse {
  id: number;
  status: "queued" | "running" | "completed" | "errored";
  overall_verdict: string;
  total_runtime_ms: number | null;
  score: number;
}

export interface StreamEvent {
  event:
    | "connected"
    | "compiling"
    | "test_started"
    | "test_finished"
    | "completed";
  submission_id?: number;
  index?: number;
  of?: number;
  verdict?: string;
  runtime_ms?: number;
  score?: number;
  passed?: number;
}
