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

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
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
