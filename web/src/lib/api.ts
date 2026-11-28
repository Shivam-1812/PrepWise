export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface HealthResponse {
  status: string;
  app: string;
  database: string;
  tables: string[];
  providers: Record<string, string>;
}

export interface DemoUser {
  id: string;
  email: string;
  name: string;
  auth_provider: string;
  created_at: string;
}

export interface DemoLoginResponse {
  user: DemoUser;
  token: string;
}

export interface LLMTestResponse {
  provider: string;
  model: string;
  used_fallback: boolean;
  reply: string;
}

export async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`API ${res.status}: ${detail}`);
  }
  return (await res.json()) as T;
}

export function getHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/health");
}

export function demoLogin(email?: string, name?: string): Promise<DemoLoginResponse> {
  return requestJson<DemoLoginResponse>("/auth/demo-login", {
    method: "POST",
    body: JSON.stringify({ email, name }),
  });
}

export function testLLM(prompt?: string): Promise<LLMTestResponse> {
  return requestJson<LLMTestResponse>("/health/llm-test", {
    method: "POST",
    body: JSON.stringify(prompt ? { prompt } : {}),
  });
}

// ---------- Phase 1: profile, skill check, baseline ----------

export interface ParsedProfile {
  name: string;
  email: string;
  summary: string;
  education: { school: string; degree: string; year: string }[];
  experience: { company: string; role: string; duration: string; description: string }[];
  skills: string[];
  projects: { name: string; description: string; tech: string[] }[];
}

export interface SkillVerdict {
  skill: string;
  evidence_found: boolean;
  depth: "shallow" | "ok" | "strong";
  note: string;
}

export interface BaselineFeedback {
  overall?: number;
  fluency?: number;
  vocabulary?: number;
  filler_score?: number;
  filler_rate_per_100_words?: number;
  words_per_minute?: number | null;
  word_count?: number;
  filler_count?: number;
  scored_on?: string;
  tips?: string[];
}

export interface ProfileResponse {
  id: string;
  user_id: string;
  source_type: string;
  parsed: ParsedProfile;
  skill_check: {
    skills: SkillVerdict[];
    flagged: SkillVerdict[];
    checked_by: string;
    parsed_by: string;
  };
  baseline_score: number | null;
  baseline_feedback: BaselineFeedback;
  updated_at: string;
}

export async function authedRequest<T>(path: string, token: string, init: RequestInit = {}): Promise<T> {
  const isForm = init.body instanceof FormData;
  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      ...(isForm ? {} : { "Content-Type": "application/json" }),
      Authorization: `Bearer ${token}`,
    },
    cache: "no-store",
  });
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") message = body.detail;
    } catch {
      /* keep default message */
    }
    const err = new Error(message) as Error & { status: number };
    err.status = res.status;
    throw err;
  }
  return (await res.json()) as T;
}

export function uploadResume(token: string, file: File): Promise<ProfileResponse> {
  const form = new FormData();
  form.append("file", file);
  return authedRequest<ProfileResponse>("/profile/resume", token, { method: "POST", body: form });
}

export function importLinkedIn(token: string, input: { text?: string; file?: File }): Promise<ProfileResponse> {
  const form = new FormData();
  if (input.file) form.append("file", input.file);
  if (input.text) form.append("text", input.text);
  return authedRequest<ProfileResponse>("/profile/linkedin", token, { method: "POST", body: form });
}

export async function getProfile(token: string, userId: string): Promise<ProfileResponse | null> {
  try {
    return await authedRequest<ProfileResponse>(`/profile/${userId}`, token);
  } catch (e) {
    if ((e as { status?: number }).status === 404) return null;
    throw e;
  }
}

export function submitBaseline(token: string, text: string, durationSec?: number): Promise<ProfileResponse> {
  return authedRequest<ProfileResponse>("/profile/baseline", token, {
    method: "POST",
    body: JSON.stringify({ text, duration_sec: durationSec }),
  });
}
