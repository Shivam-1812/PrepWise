"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, CheckCircle2, Database, Loader2, Sparkles, XCircle } from "lucide-react";
import { useAuth } from "@/components/AppShell";
import { getHealth, HealthResponse } from "@/lib/api";
import { getMemory, listSessions, seedDemo, SessionSummary, Weakness } from "@/lib/interviewApi";

const STAGES = [
  { href: "/profile", title: "Know the candidate", desc: "Resume or LinkedIn text, skill-claims check, spoken baseline." },
  { href: "/planner", title: "Plan", desc: "Company, role, rounds and persona become a day-by-day plan." },
  { href: "/interview", title: "Live mock interview", desc: "AI interviewer by voice, Monaco coding round, anti-cheat." },
  { href: "/interview", title: "Analyse in parallel", desc: "Technical accuracy, speech metrics, and eye contact." },
  { href: "/interview", title: "Adapt & remember", desc: "Easy/Medium/Hard engine plus recurring-weakness memory." },
  { href: "/report", title: "Report & coach", desc: "IRS, radar, Failure Replay, roadmap, PDF." },
];

const card = "rounded-2xl border border-slate-800 bg-slate-900/60 p-5";

export default function HomePage() {
  const { user, token, signInDemo, loading: authLoading } = useAuth();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [memory, setMemory] = useState<Weakness[]>([]);
  const [seeding, setSeeding] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getHealth().then(setHealth).catch(() => setHealth(null));
  }, []);

  const refresh = useCallback(async () => {
    if (!user || !token) return;
    try {
      setSessions((await listSessions(token)).sessions);
      setMemory((await getMemory(token, user.id)).weaknesses);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [user, token]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return (
    <div className="space-y-8">
      <section className="rounded-2xl border border-slate-800 bg-gradient-to-br from-[#381574]/40 to-slate-900 p-6 sm:p-8 space-y-4">
        <div className="inline-flex items-center gap-2 text-xs font-medium px-2.5 py-1 rounded-full bg-indigo-500/15 text-indigo-300 border border-indigo-500/30">
          <Sparkles className="h-3.5 w-3.5" /> Prototype
        </div>
        <h1 className="text-3xl font-bold tracking-tight">PrepWise: your AI mock interviewer</h1>
        <p className="text-slate-300 max-w-2xl">
          Go from resume to a scored, personalised report through a live interview that adapts to you, and remembers what you struggled with last time.
        </p>
        <div className="flex flex-wrap gap-3">
          {user ? (
            <>
              <Link href="/profile" className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-500 text-white">
                Start with your resume <ArrowRight className="h-4 w-4" />
              </Link>
              <button
                disabled={seeding}
                onClick={async () => {
                  if (!token) return;
                  setSeeding(true);
                  setError(null);
                  try {
                    await seedDemo(token);
                    await refresh();
                  } catch (e) {
                    setError((e as Error).message);
                  } finally {
                    setSeeding(false);
                  }
                }}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium border border-slate-600 hover:bg-slate-800 disabled:opacity-50"
              >
                {seeding && <Loader2 className="h-4 w-4 animate-spin" />} Load sample candidate &amp; finished session
              </button>
            </>
          ) : (
            <button onClick={() => signInDemo()} disabled={authLoading} className="px-4 py-2 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-500 text-white">
              {authLoading ? "Signing in…" : "Sign in as demo user"}
            </button>
          )}
        </div>
        {error && <p role="alert" className="text-sm text-red-300">{error}</p>}
      </section>

      <section>
        <h2 className="text-sm uppercase tracking-wider text-slate-400 mb-3">The six-stage flow</h2>
        <ol className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {STAGES.map((s, i) => (
            <li key={s.title}>
              <Link href={s.href} className={card + " block h-full hover:border-indigo-500/50"}>
                <div className="text-xs font-mono text-indigo-400">Stage {i + 1}</div>
                <div className="font-semibold">{s.title}</div>
                <div className="text-sm text-slate-400">{s.desc}</div>
              </Link>
            </li>
          ))}
        </ol>
      </section>

      {user && (
        <div className="grid gap-4 lg:grid-cols-2">
          <section className={card + " space-y-2"}>
            <h2 className="font-semibold">Interview Memory</h2>
            {memory.length === 0 ? (
              <p className="text-sm text-slate-400">Nothing remembered yet. Finish an interview and recurring weaknesses appear here; the next session starts on them.</p>
            ) : (
              <ul className="space-y-1 text-sm">
                {memory.slice(0, 6).map((w) => (
                  <li key={w.tag} className="flex justify-between rounded bg-slate-950/50 px-3 py-1.5">
                    <span>{w.tag}</span>
                    <span className="text-xs text-slate-400">seen {w.count}×</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
          <section className={card + " space-y-2"}>
            <h2 className="font-semibold">Your interviews</h2>
            {sessions.length === 0 ? (
              <p className="text-sm text-slate-400">No interviews yet.</p>
            ) : (
              <ul className="space-y-1 text-sm">
                {sessions.slice(0, 6).map((s) => (
                  <li key={s.session_id} className="flex items-center justify-between rounded bg-slate-950/50 px-3 py-1.5">
                    <span>
                      {s.company} · {s.role} <span className="text-xs text-slate-500">({s.persona})</span>
                    </span>
                    {s.status === "ended" ? (
                      <Link href={`/report?session=${s.session_id}`} className="text-indigo-300 hover:underline text-xs">
                        IRS {s.irs?.toFixed(0)} · report
                      </Link>
                    ) : (
                      <Link href="/interview" className="text-amber-300 hover:underline text-xs">in progress · resume</Link>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      )}

      <footer className="flex flex-wrap items-center gap-3 text-xs text-slate-500">
        {health ? (
          <span className="inline-flex items-center gap-1 text-emerald-400"><CheckCircle2 className="h-3.5 w-3.5" /> Backend {health.status}</span>
        ) : (
          <span className="inline-flex items-center gap-1 text-rose-400"><XCircle className="h-3.5 w-3.5" /> Backend unreachable (start FastAPI on port 8000)</span>
        )}
        {health && (
          <span className="inline-flex items-center gap-1">
            <Database className="h-3.5 w-3.5" />
            {Object.entries(health.providers).map(([k, v]) => `${k}: ${v}`).join(" · ")}
          </span>
        )}
        <Link href="/about" className="underline">What is real vs mocked today?</Link>
      </footer>
    </div>
  );
}
