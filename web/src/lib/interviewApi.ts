// Phases 2-7: planner, interview, report API types and calls.
import { API_BASE_URL, authedRequest, requestJson } from "@/lib/api";

export type Level = "Easy" | "Medium" | "Hard";

export interface PlanOptions {
  companies: { id: string; label: string; culture: string }[];
  roles: string[];
  rounds: string[];
  personas: { id: string; label: string; blurb: string }[];
  bias_traits: string[];
}

export interface SessionConfig {
  company_id: string;
  company_label: string;
  role: string;
  rounds: string[];
  persona: string;
  bias_trait: string;
  culture: string;
  question_budget: number;
  starting_difficulty: Level;
}

export interface PlanResponse {
  id: string;
  company: string;
  role: string;
  rounds: string[];
  interview_date: string | null;
  persona: string;
  culture: string;
  plan: {
    summary: string;
    num_days: number;
    generated_by: string;
    days: { day: number; focus: string; tasks: string[] }[];
  };
  session_config: SessionConfig;
}

export interface Problem {
  id: string;
  title: string;
  topic: string;
  difficulty: Level;
  statement: string;
  input_format: string;
  output_format: string;
  examples: { input: string; expected: string }[];
  hidden_test_count: number;
  starter_code: Record<string, string>;
}

export interface Question {
  id: string | null;
  text: string;
  topic: string;
  round: string;
  difficulty: Level;
  kind: "spoken" | "coding";
  problem: Problem | null;
  source: string;
}

export interface SessionView {
  session_id: string;
  status: "active" | "ended";
  company: string;
  role: string;
  persona: string;
  difficulty: Level;
  config: SessionConfig;
  schedule: string[];
  question_budget: number;
  turn_index: number;
  current_question: Question | null;
  memory_applied: string[];
  weaknesses: string[];
  transcript: {
    turn_index: number;
    round: string;
    question: string;
    answer: string;
    score: number | null;
    difficulty: Level;
    correct: string | null;
    feedback: string | null;
  }[];
  event_counts: Record<string, number>;
}

export interface TurnResponse {
  turn_index: number;
  evaluation: { score: number; correct: "true" | "partial" | "false"; feedback: string; topic: string };
  speech: { wpm: number | null; filler_count: number; fillers_per_100_words: number; pause_count: number };
  confident: boolean;
  transition: { previous: Level; new: Level; behaviour: string; topic_switch: boolean };
  difficulty: Level;
  done: boolean;
  next_question: Question | null;
  memory_applied: string[];
}

export interface CodeRunResponse {
  passed: number;
  total: number;
  pass_ratio: number;
  results: {
    passed: boolean;
    hidden: boolean;
    stdout: string;
    expected: string;
    stderr: string;
    error: string | null;
    runtime_ms: number;
  }[];
  review: { correctness: string; time_complexity: string; space_complexity: string; style: string; reviewed_by: string };
  followup_question: string;
  runner: string;
}

export interface Report {
  session_id: string;
  company: string;
  role: string;
  persona: string;
  persona_is_simulation: boolean;
  notes: string[];
  irs: number;
  scores: { technical: number; communication: number; confidence: number; behavioral: number };
  radar: Record<string, number>;
  strengths: string[];
  weak_areas: string[];
  per_question: {
    turn_index: number;
    round: string;
    difficulty: Level;
    topic: string;
    question: string;
    score: number | null;
    correct: string | null;
    wpm: number | null;
    fillers_per_100_words: number | null;
    eye_contact_pct: number | null;
  }[];
  difficulty_path: Level[];
  failure_replay: {
    turn_index: number;
    t_offset_sec: number;
    round: string;
    question: string;
    answer: string;
    score: number;
    what_was_missing: string[];
    feedback: string;
    better_answer: string;
  }[];
  roadmap: { area: string; kind: string; note: string; resources: { title: string; url: string }[] }[];
  memory_tags: string[];
  avg_eye_contact_pct: number | null;
  speech_summary: { avg_wpm: number | null; avg_fillers_per_100_words: number; total_pauses: number };
  integrity: { events: Record<string, number>; note: string };
  ats: {
    score: number;
    matched_keywords: string[];
    missing_keywords: string[];
    tips: string[];
    generated_by: string;
  } | null;
  rejection: { triggered: boolean; threshold: number; message: string; reasons: string[] };
}

export interface SessionSummary {
  session_id: string;
  status: string;
  company: string;
  role: string;
  persona: string;
  started_at: string;
  ended_at: string | null;
  irs: number | null;
}

export interface Weakness {
  tag: string;
  category: string;
  count: number;
  last_seen_at: string;
}

export const getPlanOptions = () => requestJson<PlanOptions>("/planner/options");

export function generatePlan(
  token: string,
  body: { company: string; role: string; rounds: string[]; persona: string; interview_date?: string; bias_trait?: string }
) {
  return authedRequest<PlanResponse>("/planner/generate", token, { method: "POST", body: JSON.stringify(body) });
}

export async function getLatestPlan(token: string, userId: string): Promise<PlanResponse | null> {
  try {
    return await authedRequest<PlanResponse>(`/planner/${userId}`, token);
  } catch (e) {
    if ((e as { status?: number }).status === 404) return null;
    throw e;
  }
}

export const startInterview = (token: string, planId?: string) =>
  authedRequest<SessionView>("/interview/start", token, { method: "POST", body: JSON.stringify({ plan_id: planId }) });

export const getSession = (token: string, id: string) => authedRequest<SessionView>(`/interview/session/${id}`, token);

export const sendTurn = (
  token: string,
  body: {
    session_id: string;
    transcript: string;
    duration_sec: number;
    eye_contact_pct?: number | null;
    pause_count?: number;
    interrupted?: boolean;
  }
) => authedRequest<TurnResponse>("/interview/turn", token, { method: "POST", body: JSON.stringify(body) });

export const runCode = (token: string, body: { session_id: string; language: string; source_code: string }) =>
  authedRequest<CodeRunResponse>("/interview/code/run", token, { method: "POST", body: JSON.stringify(body) });

export const logIntegrityEvent = (token: string, session_id: string, type: "paste" | "tab_switch") =>
  authedRequest<{ counts: Record<string, number> }>("/interview/event", token, {
    method: "POST",
    body: JSON.stringify({ session_id, type }),
  });

export const endInterview = (token: string, session_id: string) =>
  authedRequest<Report>("/interview/end", token, { method: "POST", body: JSON.stringify({ session_id }) });

export const listSessions = (token: string) =>
  authedRequest<{ sessions: SessionSummary[] }>("/interview/sessions", token);

export const getReport = (token: string, id: string) => authedRequest<Report>(`/report/${id}`, token);

export const getMemory = (token: string, userId: string) =>
  authedRequest<{ weaknesses: Weakness[] }>(`/memory/${userId}`, token);

export const seedDemo = (token: string) =>
  authedRequest<{ session_id: string; created: boolean }>("/demo/seed", token, { method: "POST" });

export const debrief = (token: string, id: string, reply?: string) =>
  authedRequest<{
    rejection: Report["rejection"];
    review: null | { checks: { item: string; ok: boolean }[]; score: number; out_of: number; coach: string };
  }>(`/report/${id}/debrief`, token, { method: "POST", body: JSON.stringify(reply === undefined ? {} : { reply }) });

export async function downloadReportPdf(token: string, id: string): Promise<void> {
  const res = await fetch(`${API_BASE_URL}/report/${id}/pdf`, { headers: { Authorization: `Bearer ${token}` } });
  if (!res.ok) throw new Error(`Could not download the PDF (${res.status}).`);
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = `prepwise-report-${id}.pdf`;
  a.click();
  URL.revokeObjectURL(url);
}
