"use client";

import { useEffect, useState } from "react";
import dynamic from "next/dynamic";
import { CheckCircle2, Loader2, Play, XCircle } from "lucide-react";
import { CodeRunResponse, Problem, runCode } from "@/lib/interviewApi";

const Monaco = dynamic(() => import("@monaco-editor/react"), {
  ssr: false,
  loading: () => <div className="p-4 text-sm text-slate-400">Loading editor…</div>,
});

const LANGS = [
  { id: "python", label: "Python", monaco: "python" },
  { id: "javascript", label: "JavaScript", monaco: "javascript" },
  { id: "java", label: "Java", monaco: "java" },
  { id: "cpp", label: "C++", monaco: "cpp" },
];

export default function CodeRound({
  token,
  sessionId,
  problem,
  onRun,
}: {
  token: string;
  sessionId: string;
  problem: Problem;
  onRun: (res: CodeRunResponse) => void;
}) {
  const [lang, setLang] = useState("python");
  const [sources, setSources] = useState<Record<string, string>>(problem.starter_code);
  const [plain, setPlain] = useState(false);
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<CodeRunResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setSources(problem.starter_code);
    setResult(null);
    setError(null);
  }, [problem.id, problem.starter_code]);

  async function run() {
    setRunning(true);
    setError(null);
    try {
      const res = await runCode(token, { session_id: sessionId, language: lang, source_code: sources[lang] ?? "" });
      setResult(res);
      onRun(res);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="space-y-3">
      <div className="rounded-lg border border-slate-800 bg-slate-950/50 p-3 text-sm space-y-1">
        <div className="font-medium">
          {problem.title} <span className="text-xs text-slate-500">({problem.difficulty} · {problem.topic})</span>
        </div>
        <p className="text-slate-300">{problem.statement}</p>
        <p className="text-xs text-slate-500">Input: {problem.input_format} Output: {problem.output_format}</p>
        {problem.examples.map((ex, i) => (
          <pre key={i} className="rounded bg-slate-900 p-2 text-xs text-slate-300 overflow-x-auto">
            {`Example ${i + 1}\ninput:\n${ex.input}\nexpected: ${ex.expected}`}
          </pre>
        ))}
        <p className="text-xs text-slate-500">{problem.hidden_test_count} hidden tests also run.</p>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <select
          value={lang}
          onChange={(e) => setLang(e.target.value)}
          className="rounded-lg bg-slate-950 border border-slate-700 p-2 text-sm"
          aria-label="Language"
        >
          {LANGS.map((l) => (
            <option key={l.id} value={l.id}>
              {l.label}
            </option>
          ))}
        </select>
        <button
          onClick={run}
          disabled={running}
          className="inline-flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white"
        >
          {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
          {running ? "Running…" : "Run tests"}
        </button>
        <button onClick={() => setPlain((p) => !p)} className="text-xs text-slate-400 underline">
          {plain ? "Use Monaco editor" : "Editor not loading? Use plain editor"}
        </button>
      </div>

      <div className="rounded-lg border border-slate-800 overflow-hidden">
        {plain ? (
          <textarea
            value={sources[lang] ?? ""}
            onChange={(e) => setSources({ ...sources, [lang]: e.target.value })}
            spellCheck={false}
            className="h-72 w-full bg-slate-950 p-3 font-mono text-sm"
            aria-label="Code editor"
          />
        ) : (
          <Monaco
            height="18rem"
            theme="vs-dark"
            language={LANGS.find((l) => l.id === lang)?.monaco}
            value={sources[lang] ?? ""}
            onChange={(v) => setSources({ ...sources, [lang]: v ?? "" })}
            options={{ minimap: { enabled: false }, fontSize: 14, scrollBeyondLastLine: false }}
          />
        )}
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-300">
          {error}
        </div>
      )}

      {result && (
        <div className="rounded-lg border border-slate-800 bg-slate-950/50 p-3 space-y-2 text-sm">
          <div className={result.passed === result.total ? "text-emerald-400 font-medium" : "text-amber-300 font-medium"}>
            {result.passed}/{result.total} tests passed <span className="text-xs text-slate-500">(runner: {result.runner})</span>
          </div>
          <ul className="space-y-1">
            {result.results.map((r, i) => (
              <li key={i} className="flex items-start gap-2">
                {r.passed ? <CheckCircle2 className="h-4 w-4 text-emerald-400 mt-0.5" /> : <XCircle className="h-4 w-4 text-red-400 mt-0.5" />}
                <div className="min-w-0">
                  <span>
                    {r.hidden ? `Hidden test ${i + 1}` : `Test ${i + 1}`} · {r.runtime_ms} ms
                  </span>
                  {!r.passed && !r.hidden && (
                    <pre className="text-xs text-slate-400 whitespace-pre-wrap">
                      {r.error ? `${r.error}\n${r.stderr}` : `got: ${r.stdout.trim() || "(nothing)"}\nexpected: ${r.expected}`}
                    </pre>
                  )}
                  {!r.passed && r.hidden && r.error && <div className="text-xs text-slate-400">{r.error}</div>}
                </div>
              </li>
            ))}
          </ul>
          <div className="text-xs text-slate-400 border-t border-slate-800 pt-2">
            Review ({result.review.reviewed_by}): {result.review.correctness} Time: {result.review.time_complexity}. Space: {result.review.space_complexity}.{" "}
            {result.review.style}
          </div>
        </div>
      )}
    </div>
  );
}
