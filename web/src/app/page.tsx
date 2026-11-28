"use client";

import React, { useEffect, useState } from "react";
import {
  CheckCircle2,
  Database,
  RefreshCw,
  Send,
  Server,
  ShieldCheck,
  Sparkles,
  UserCheck,
  XCircle,
} from "lucide-react";
import { useAuth } from "@/components/AppShell";
import { getHealth, HealthResponse, LLMTestResponse, testLLM } from "@/lib/api";

const SIX_STAGES = [
  { step: "1", title: "Know the Candidate", desc: "Resume PDF parse, truthfulness check, and spoken baseline chat." },
  { step: "2", title: "Plan", desc: "Target company, role, rounds, persona, and day-by-day checklist." },
  { step: "3", title: "Run Live Interview", desc: "Voice loop, 4 interviewer personas, Monaco coding round, anti-cheat." },
  { step: "4", title: "Analyse in Parallel", desc: "Pipeline A (technical), B (speech/fillers), C (MediaPipe eye contact)." },
  { step: "5", title: "Adapt & Remember", desc: "Deterministic Easy/Medium/Hard engine + Interview Memory System." },
  { step: "6", title: "Report & Coach", desc: "IRS (40/30/20/10), radar chart, Failure Replay, roadmap & PDF." },
];

export default function HomePage() {
  const { user, signInDemo, loading: authLoading } = useAuth();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [checkingHealth, setCheckingHealth] = useState(false);

  const [llmPrompt, setLlmPrompt] = useState(
    "Reply with 'PrepWise LLM ready' and give one 1-sentence interview tip."
  );
  const [llmResult, setLlmResult] = useState<LLMTestResponse | null>(null);
  const [llmError, setLlmError] = useState<string | null>(null);
  const [testingLlm, setTestingLlm] = useState(false);

  async function refreshHealth() {
    setCheckingHealth(true);
    setHealthError(null);
    try {
      const data = await getHealth();
      setHealth(data);
    } catch (err) {
      setHealth(null);
      setHealthError(err instanceof Error ? err.message : "Failed to reach backend");
    } finally {
      setCheckingHealth(false);
    }
  }

  async function handleTestLLM(e: React.FormEvent) {
    e.preventDefault();
    setTestingLlm(true);
    setLlmError(null);
    try {
      const res = await testLLM(llmPrompt);
      setLlmResult(res);
    } catch (err) {
      setLlmError(err instanceof Error ? err.message : "LLM test failed");
    } finally {
      setTestingLlm(false);
    }
  }

  useEffect(() => {
    void refreshHealth();
  }, []);

  return (
    <div className="space-y-8">
      <section className="rounded-2xl border border-slate-800 bg-gradient-to-br from-slate-900 to-[#0f172a] p-6 sm:p-8">
        <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-6">
          <div className="space-y-2 max-w-2xl">
            <div className="inline-flex items-center gap-2 text-xs font-medium px-2.5 py-1 rounded-full bg-indigo-500/15 text-indigo-300 border border-indigo-500/30">
              <Sparkles className="h-3.5 w-3.5" />
              Phase 0 — Foundation Skeleton
            </div>
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-white">
              PrepWise AI Mock Interviewer
            </h1>
            <p className="text-slate-400 text-sm sm:text-base">
              Full-stack skeleton running Next.js + FastAPI + SQLite with swappable provider
              interfaces (`LLMClient`, `STTClient`, `TTSClient`, `CodeRunner`, `Storage`, `Store`).
            </p>
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-4 min-w-[260px]">
            <div className="flex items-center gap-2 text-xs uppercase tracking-wider text-slate-400 mb-2">
              <UserCheck className="h-4 w-4 text-indigo-400" />
              Demo Candidate Session
            </div>
            {user ? (
              <div className="space-y-1">
                <p className="text-sm font-semibold text-emerald-300">Signed in as {user.name}</p>
                <p className="text-xs text-slate-400">{user.email}</p>
                <p className="text-[11px] font-mono text-slate-500">ID: {user.id}</p>
              </div>
            ) : (
              <div className="space-y-2">
                <p className="text-xs text-slate-400">Not signed in yet.</p>
                <button
                  onClick={() => signInDemo()}
                  disabled={authLoading}
                  className="w-full px-3 py-2 rounded-lg text-xs font-medium bg-indigo-600 hover:bg-indigo-500 text-white"
                >
                  {authLoading ? "Signing in..." : "Sign in as Demo User"}
                </button>
              </div>
            )}
          </div>
        </div>
      </section>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Backend & Database Health Card */}
        <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <Server className="h-5 w-5 text-indigo-400" />
              <h2 className="font-semibold text-lg">Backend & SQLite Health</h2>
            </div>
            <button
              onClick={refreshHealth}
              disabled={checkingHealth}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-800 hover:bg-slate-700 border border-slate-700"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${checkingHealth ? "animate-spin" : ""}`} />
              Refresh
            </button>
          </div>

          {health ? (
            <div className="space-y-4">
              <div className="flex items-center gap-2 text-sm text-emerald-400">
                <CheckCircle2 className="h-4 w-4" />
                <span>
                  API: <strong>{health.status}</strong> · DB: <strong>{health.database}</strong>
                </span>
              </div>

              <div>
                <div className="flex items-center gap-1.5 text-xs font-medium text-slate-400 mb-2">
                  <Database className="h-3.5 w-3.5" />
                  SQLite Tables ({health.tables.length})
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {health.tables.map((t) => (
                    <span
                      key={t}
                      className="px-2 py-0.5 rounded-md text-xs font-mono bg-slate-800 text-slate-200 border border-slate-700"
                    >
                      {t}
                    </span>
                  ))}
                </div>
              </div>

              <div>
                <div className="flex items-center gap-1.5 text-xs font-medium text-slate-400 mb-2">
                  <ShieldCheck className="h-3.5 w-3.5" />
                  Active Providers
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                  {Object.entries(health.providers).map(([key, val]) => (
                    <div
                      key={key}
                      className="rounded-lg bg-slate-950/70 border border-slate-800 px-3 py-2"
                    >
                      <div className="text-[11px] uppercase text-slate-500">{key}</div>
                      <div className="text-xs font-mono text-indigo-300">{val}</div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-300 flex items-start gap-2.5">
              <XCircle className="h-5 w-5 shrink-0 mt-0.5" />
              <div>
                <p className="font-medium">Backend unreachable</p>
                <p className="text-xs text-rose-200/80 mt-1">
                  {healthError || "Start FastAPI on port 8000 and click Refresh."}
                </p>
              </div>
            </div>
          )}
        </section>

        {/* Test LLM Call Card */}
        <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-6 space-y-4">
          <div className="flex items-center gap-2.5">
            <Sparkles className="h-5 w-5 text-indigo-400" />
            <h2 className="font-semibold text-lg">Provider Smoke Test (`LLMClient`)</h2>
          </div>

          <form onSubmit={handleTestLLM} className="space-y-3">
            <textarea
              value={llmPrompt}
              onChange={(e) => setLlmPrompt(e.target.value)}
              rows={3}
              className="w-full rounded-xl bg-slate-950 border border-slate-800 px-3.5 py-2.5 text-sm text-slate-100 focus:outline-none focus:border-indigo-500"
            />
            <button
              type="submit"
              disabled={testingLlm}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white"
            >
              <Send className="h-4 w-4" />
              {testingLlm ? "Calling LLMClient..." : "Run Test LLM Call"}
            </button>
          </form>

          {llmResult && (
            <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-4 space-y-2">
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>
                  Provider: <strong className="text-indigo-300">{llmResult.provider}</strong> (
                  {llmResult.model})
                </span>
                {llmResult.used_fallback && (
                  <span className="px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-300 border border-amber-500/30">
                    Mock fallback
                  </span>
                )}
              </div>
              <p className="text-sm text-slate-200 whitespace-pre-wrap">{llmResult.reply}</p>
            </div>
          )}

          {llmError && (
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300">
              {llmError}
            </div>
          )}
        </section>
      </div>

      {/* Six-Stage Architecture Flow */}
      <section className="space-y-3">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-400">
          Six-Stage Prototype Flow
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {SIX_STAGES.map((stage) => (
            <div
              key={stage.step}
              className="rounded-xl border border-slate-800 bg-slate-900/40 p-4 space-y-1.5"
            >
              <div className="text-xs font-mono text-indigo-400">Stage {stage.step}</div>
              <div className="font-semibold text-slate-100">{stage.title}</div>
              <p className="text-xs text-slate-400 leading-relaxed">{stage.desc}</p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
