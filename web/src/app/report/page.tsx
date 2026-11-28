"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  CartesianGrid,
  Line,
  LineChart,
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  RadialBar,
  RadialBarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Download, ExternalLink, Loader2 } from "lucide-react";
import { useAuth } from "@/components/AppShell";
import {
  debrief,
  downloadReportPdf,
  getMemory,
  getReport,
  listSessions,
  Report,
  Weakness,
} from "@/lib/interviewApi";

const card = "rounded-2xl border border-slate-800 bg-slate-900/60 p-5";
const ACCENT = "#B866FF"; // lighter step of Royal Purple (#A200FF) for contrast on the dark surface
const GRID = "#334155";
const TEXT = "#94a3b8";
const LEVELS = { Easy: 1, Medium: 2, Hard: 3 } as const;

export default function ReportPage() {
  return (
    <Suspense fallback={<div className={card}>Loading report…</div>}>
      <ReportInner />
    </Suspense>
  );
}

function ReportInner() {
  const { user, token } = useAuth();
  const params = useSearchParams();
  const wanted = params.get("session");
  const [sessionId, setSessionId] = useState<string | null>(wanted);
  const [report, setReport] = useState<Report | null>(null);
  const [memory, setMemory] = useState<Weakness[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [pdfBusy, setPdfBusy] = useState(false);

  useEffect(() => {
    if (!user || !token) return;
    let cancelled = false;
    (async () => {
      try {
        let id = wanted;
        if (!id) {
          const { sessions } = await listSessions(token);
          id = sessions.find((s) => s.status === "ended")?.session_id ?? null;
        }
        if (cancelled) return;
        setSessionId(id);
        if (id) setReport(await getReport(token, id));
        setMemory((await getMemory(token, user.id)).weaknesses);
      } catch (e) {
        if (!cancelled) setError((e as Error).message);
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [user, token, wanted]);

  if (!user || !token) {
    return (
      <div className={card}>
        <h1 className="text-2xl font-bold">IRS Report</h1>
        <p className="mt-2 text-sm text-slate-400">Use “Demo Sign In” (top right) to get started.</p>
      </div>
    );
  }
  if (loading) {
    return (
      <div className={card + " flex items-center gap-2"}>
        <Loader2 className="h-4 w-4 animate-spin" /> Loading report…
      </div>
    );
  }
  if (!report || !sessionId) {
    return (
      <div className={card + " space-y-3"}>
        <h1 className="text-2xl font-bold">IRS Report</h1>
        {error && <p role="alert" className="text-sm text-red-300">{error}</p>}
        <p className="text-sm text-slate-400">No finished interview yet. Run one, or load the sample candidate from the Overview page.</p>
        <Link href="/interview" className="inline-block px-4 py-2 rounded-lg text-sm bg-indigo-600 text-white">Start an interview</Link>
      </div>
    );
  }

  const s = report.scores;
  const tiles: [string, number, string][] = [
    ["Technical", s.technical, "40%"],
    ["Communication", s.communication, "30%"],
    ["Confidence", s.confidence, "20%"],
    ["Behavioral", s.behavioral, "10%"],
  ];
  const radarData = Object.entries(report.radar).map(([k, v]) => ({ dimension: k.replace("_", " "), value: v }));
  const pathData = report.difficulty_path.map((d, i) => ({ step: i === 0 ? "Start" : `Q${i}`, level: LEVELS[d], name: d }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Interview report</h1>
          <p className="text-sm text-slate-400">
            {report.company} · {report.role} · {report.persona} interviewer{report.persona_is_simulation && " (simulation)"}
          </p>
        </div>
        <button
          onClick={async () => {
            setPdfBusy(true);
            try {
              await downloadReportPdf(token, sessionId);
            } catch (e) {
              setError((e as Error).message);
            } finally {
              setPdfBusy(false);
            }
          }}
          disabled={pdfBusy}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white"
        >
          {pdfBusy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Download className="h-4 w-4" />} Download PDF
        </button>
      </div>
      {error && <div role="alert" className="rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-300">{error}</div>}

      {report.notes.map((n) => (
        <div key={n} className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-4 py-2 text-sm text-amber-200">{n}</div>
      ))}

      {/* IRS + components */}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className={card + " flex flex-col items-center"}>
          <div className="text-xs uppercase text-slate-400">Interview Readiness Score</div>
          <div className="relative h-44 w-44">
            <ResponsiveContainer>
              <RadialBarChart innerRadius="78%" outerRadius="100%" data={[{ v: report.irs }]} startAngle={90} endAngle={-270}>
                <PolarAngleAxis type="number" domain={[0, 100]} tick={false} />
                <RadialBar dataKey="v" fill={ACCENT} background={{ fill: GRID }} cornerRadius={6} isAnimationActive={false} />
              </RadialBarChart>
            </ResponsiveContainer>
            <div className="absolute inset-0 flex flex-col items-center justify-center">
              <div className="text-4xl font-bold" data-testid="irs">{report.irs.toFixed(1)}</div>
              <div className="text-xs text-slate-500">out of 100</div>
            </div>
          </div>
          <div className="mt-2 grid grid-cols-2 gap-2 w-full text-sm">
            {tiles.map(([k, v, w]) => (
              <div key={k} className="rounded-lg bg-slate-950/50 px-3 py-2">
                <div className="text-xs text-slate-500">{k} ({w})</div>
                <div className="font-semibold">{v.toFixed(1)}</div>
              </div>
            ))}
          </div>
        </div>

        <div className={card}>
          <div className="text-sm font-medium mb-1">Skill radar</div>
          <div className="h-56" role="img" aria-label={"Radar: " + radarData.map((d) => `${d.dimension} ${d.value}`).join(", ")}>
            <ResponsiveContainer>
              <RadarChart data={radarData} outerRadius="72%">
                <PolarGrid stroke={GRID} />
                <PolarAngleAxis dataKey="dimension" tick={{ fill: TEXT, fontSize: 11 }} />
                <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
                <Radar dataKey="value" stroke={ACCENT} fill={ACCENT} fillOpacity={0.25} strokeWidth={2} dot={{ r: 3, fill: ACCENT }} isAnimationActive={false} />
                <Tooltip contentStyle={{ background: "#0f172a", border: "1px solid #334155", fontSize: 12 }} formatter={(v) => [Number(v).toFixed(0), "score"]} />
              </RadarChart>
            </ResponsiveContainer>
          </div>
          <table className="w-full text-xs text-slate-400">
            <tbody>
              {radarData.map((d) => (
                <tr key={d.dimension}>
                  <td className="capitalize py-0.5">{d.dimension}</td>
                  <td className="text-right text-slate-200">{d.value.toFixed(0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className={card + " space-y-3"}>
          <div>
            <div className="text-sm font-medium">Difficulty path</div>
            <div className="h-28" role="img" aria-label={"Difficulty path: " + report.difficulty_path.join(", ")}>
              <ResponsiveContainer>
                <LineChart data={pathData} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
                  <CartesianGrid stroke={GRID} strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="step" tick={{ fill: TEXT, fontSize: 10 }} axisLine={false} tickLine={false} />
                  <YAxis domain={[1, 3]} ticks={[1, 2, 3]} tickFormatter={(v) => ["", "Easy", "Med", "Hard"][v]} tick={{ fill: TEXT, fontSize: 10 }} axisLine={false} tickLine={false} />
                  <Tooltip contentStyle={{ background: "#0f172a", border: "1px solid #334155", fontSize: 12 }} formatter={(_v, _n, p) => [p.payload.name, "level"]} />
                  <Line type="stepAfter" dataKey="level" stroke={ACCENT} strokeWidth={2} dot={{ r: 4, fill: ACCENT, stroke: "#0f172a", strokeWidth: 2 }} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
          <List title="Strengths" items={report.strengths} empty="None identified yet." tone="text-emerald-300" />
          <List title="Weak areas" items={report.weak_areas} empty="None identified." tone="text-amber-300" />
          <div className="text-xs text-slate-400">
            Avg eye contact: {report.avg_eye_contact_pct ?? "n/a"}
            {report.avg_eye_contact_pct !== null && "%"} · pace {report.speech_summary.avg_wpm ?? "n/a"} wpm · fillers{" "}
            {report.speech_summary.avg_fillers_per_100_words}/100 words · long pauses {report.speech_summary.total_pauses}
          </div>
        </div>
      </div>

      {/* per-question */}
      <div className={card + " overflow-x-auto"}>
        <div className="text-sm font-medium mb-2">Per-question results</div>
        <table className="w-full text-sm">
          <thead className="text-xs text-slate-500 text-left">
            <tr>
              <th className="py-1">#</th><th>Round</th><th>Level</th><th>Score</th><th>Question</th><th>WPM</th><th>Fillers/100</th><th>Eye</th>
            </tr>
          </thead>
          <tbody>
            {report.per_question.map((q) => (
              <tr key={q.turn_index} className="border-t border-slate-800 align-top">
                <td className="py-1.5">{q.turn_index + 1}</td>
                <td>{q.round}</td>
                <td>{q.difficulty}</td>
                <td className={(q.score ?? 0) >= 7 ? "text-emerald-300" : (q.score ?? 0) >= 5 ? "text-amber-300" : "text-red-300"}>
                  {(q.score ?? 0).toFixed(1)}
                </td>
                <td className="max-w-md text-slate-300">{q.question}</td>
                <td>{q.wpm ?? "–"}</td>
                <td>{q.fillers_per_100_words ?? "–"}</td>
                <td>{q.eye_contact_pct === null ? "–" : `${q.eye_contact_pct}%`}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* failure replay */}
      <div className={card + " space-y-3"}>
        <div className="text-sm font-medium">Failure Replay</div>
        {report.failure_replay.length === 0 ? (
          <p className="text-sm text-slate-400">No answers scored below the failure threshold. 🎯</p>
        ) : (
          report.failure_replay.map((f) => (
            <div key={f.turn_index} className="rounded-xl border border-slate-800 bg-slate-950/40 p-4 space-y-2 text-sm">
              <div className="flex justify-between text-xs text-slate-500">
                <span>Q{f.turn_index + 1} · {f.round} · at ~{Math.floor(f.t_offset_sec / 60)}:{String(f.t_offset_sec % 60).padStart(2, "0")}</span>
                <span className="text-red-300">{f.score.toFixed(1)}/10</span>
              </div>
              <div className="text-indigo-200">{f.question}</div>
              <div><span className="text-slate-500">Your answer: </span>{f.answer || "(no answer)"}</div>
              {f.what_was_missing.length > 0 && <div className="text-amber-300">Missing: {f.what_was_missing.join(", ")}</div>}
              <div className="rounded-lg bg-emerald-500/10 border border-emerald-500/30 p-3">
                <span className="text-emerald-300 font-medium">Better answer: </span>{f.better_answer}
              </div>
            </div>
          ))
        )}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        {/* roadmap */}
        <div className={card + " space-y-2"}>
          <div className="text-sm font-medium">Improvement roadmap</div>
          {report.roadmap.length === 0 && <p className="text-sm text-slate-400">No weak areas to work on right now.</p>}
          {report.roadmap.map((r) => (
            <div key={r.area} className="text-sm">
              <div className="font-medium capitalize">{r.area}</div>
              {r.resources.map((x) => (
                <a key={x.url} href={x.url} target="_blank" rel="noreferrer" className="flex items-center gap-1 text-indigo-300 hover:underline text-xs">
                  <ExternalLink className="h-3 w-3" /> {x.title}
                </a>
              ))}
              {r.note && <div className="text-xs text-slate-500">{r.note}</div>}
            </div>
          ))}
        </div>

        {/* memory */}
        <div className={card + " space-y-2"}>
          <div className="text-sm font-medium">Interview Memory: recurring weaknesses</div>
          {memory.length === 0 ? (
            <p className="text-sm text-slate-400">Nothing remembered yet.</p>
          ) : (
            <ul className="space-y-1 text-sm">
              {memory.slice(0, 8).map((w) => (
                <li key={w.tag} className="flex justify-between rounded bg-slate-950/50 px-3 py-1.5">
                  <span>{w.tag}</span>
                  <span className="text-xs text-slate-400">seen {w.count}×</span>
                </li>
              ))}
            </ul>
          )}
          <p className="text-xs text-slate-500">The next session asks about these first.</p>
        </div>
      </div>

      {report.ats && (
        <div className={card + " space-y-1 text-sm"}>
          <div className="font-medium">ATS resume score: {report.ats.score}/100 <span className="text-xs text-slate-500">({report.ats.generated_by})</span></div>
          {report.ats.missing_keywords.length > 0 && <div className="text-slate-400">Missing keywords: {report.ats.missing_keywords.join(", ")}</div>}
          {report.ats.tips.map((t) => <div key={t} className="text-slate-300">• {t}</div>)}
        </div>
      )}

      <Debrief token={token} sessionId={sessionId} report={report} />

      <div className="text-xs text-slate-500">
        Integrity log: {Object.keys(report.integrity.events).length ? Object.entries(report.integrity.events).map(([k, v]) => `${k} ×${v}`).join(", ") : "no paste or tab-switch events"}.{" "}
        {report.integrity.note}
      </div>
    </div>
  );
}

function List({ title, items, empty, tone }: { title: string; items: string[]; empty: string; tone: string }) {
  return (
    <div>
      <div className="text-xs uppercase text-slate-500">{title}</div>
      {items.length === 0 ? <div className="text-sm text-slate-500">{empty}</div> : <ul className={`text-sm ${tone}`}>{items.map((i) => <li key={i}>• {i}</li>)}</ul>}
    </div>
  );
}

function Debrief({ token, sessionId, report }: { token: string; sessionId: string; report: Report }) {
  const [open, setOpen] = useState(report.rejection.triggered);
  const [reply, setReply] = useState("");
  const [result, setResult] = useState<Awaited<ReturnType<typeof debrief>>["review"]>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  if (!open) {
    return (
      <button onClick={() => setOpen(true)} className="text-sm underline text-slate-400">
        Practise a mock rejection debrief
      </button>
    );
  }
  return (
    <div className={card + " space-y-3 text-sm"}>
      <div className="font-medium">Mock rejection debrief{!report.rejection.triggered && " (practice)"}</div>
      <div className="rounded-lg bg-slate-950/60 border border-slate-800 p-3 space-y-2">
        <div className="text-xs text-slate-500">Simulated recruiter message</div>
        <p>
          {report.rejection.message ||
            `Thank you for interviewing for the ${report.role} role at ${report.company}. We have decided not to move forward at this time. ${report.rejection.reasons.join(" ")}`}
        </p>
      </div>
      <label className="block space-y-1">
        <span className="text-slate-300">Write your professional reply to the recruiter</span>
        <textarea value={reply} onChange={(e) => setReply(e.target.value)} rows={5} className="w-full rounded-lg bg-slate-950 border border-slate-700 p-3" />
      </label>
      {err && <p role="alert" className="text-red-300">{err}</p>}
      <button
        disabled={busy}
        className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white"
        onClick={async () => {
          setBusy(true);
          setErr(null);
          try {
            setResult((await debrief(token, sessionId, reply)).review);
          } catch (e) {
            setErr((e as Error).message);
          } finally {
            setBusy(false);
          }
        }}
      >
        {busy && <Loader2 className="h-4 w-4 animate-spin" />} Get coaching
      </button>
      {result && (
        <div className="space-y-1">
          <div className="font-medium">{result.score}/{result.out_of} · {result.coach}</div>
          <ul>
            {result.checks.map((c) => (
              <li key={c.item} className={c.ok ? "text-emerald-300" : "text-amber-300"}>{c.ok ? "✓" : "✗"} {c.item}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
