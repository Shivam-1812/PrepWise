const REAL: [string, string][] = [
  ["Resume parsing + skill-claims check", "Real (LLM when a key is set, rule-based fallback otherwise)"],
  ["AI interviewer personas and company culture", "Real prompt presets: 4 personas, 4 culture profiles"],
  ["Voice in / out", "Browser speech recognition and synthesis (Chrome); typed fallback"],
  ["Coding round", "Monaco + local runner or hosted Judge0; Python/JS/Java/C++"],
  ["Eye contact", "MediaPipe Face Landmarker in the browser; numbers only, no video stored"],
  ["Speech metrics", "Computed from transcript + timing (no pitch analysis)"],
  ["Adaptive difficulty", "Deterministic Easy/Medium/Hard state machine"],
  ["IRS, report, PDF", "Real 40/30/20/10 formula; PDF rendered from the stored report"],
];
const MOCKED: [string, string, string][] = [
  ["LinkedIn import", "Paste text or PDF export", "LinkedIn OAuth + API"],
  ["Company intelligence", "Hand-written notes for 4 company presets", "RAG over a vector DB of company data"],
  ["Interview Memory", "Weakness tags in one SQLite table", "Tuned, possibly ML-ranked, in PostgreSQL"],
  ["Failure Replay", "Transcript-linked, no video", "Recorded replay stored in S3"],
  ["Anti-cheat", "Paste and tab-switch events only", "Gaze-deviation flags, snapshots, anomaly rules"],
  ["Auth", "Demo user", "OAuth + JWT, roles, consent management"],
  ["Data stores", "SQLite file, local folder", "PostgreSQL + MongoDB + Redis + S3"],
  ["Backend", "One FastAPI monolith", "Microservices, Celery workers, WebRTC"],
  ["Code sandbox", "Local subprocess (not a sandbox) or hosted Judge0", "Self-hosted, isolated Judge0"],
];

export default function AboutPage() {
  return (
    <div className="space-y-8 max-w-4xl">
      <div>
        <h1 className="text-2xl font-bold">What is real today, and what comes next</h1>
        <p className="text-sm text-slate-400">PrepWise is a prototype that proves the core loop end to end. Every shortcut below is behind an interface that production swaps out.</p>
      </div>
      <section className="space-y-2">
        <h2 className="font-semibold">Real in this prototype</h2>
        <ul className="divide-y divide-slate-800 rounded-xl border border-slate-800">
          {REAL.map(([a, b]) => (
            <li key={a} className="grid sm:grid-cols-2 gap-1 px-4 py-2 text-sm">
              <span className="font-medium">{a}</span>
              <span className="text-slate-400">{b}</span>
            </li>
          ))}
        </ul>
      </section>
      <section className="space-y-2">
        <h2 className="font-semibold">Mocked or simplified, and the production version</h2>
        <div className="overflow-x-auto rounded-xl border border-slate-800">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-slate-500">
              <tr><th className="px-4 py-2">Area</th><th>Prototype</th><th>Production</th></tr>
            </thead>
            <tbody>
              {MOCKED.map(([a, b, c]) => (
                <tr key={a} className="border-t border-slate-800">
                  <td className="px-4 py-2 font-medium">{a}</td>
                  <td className="text-slate-400 pr-3">{b}</td>
                  <td className="text-indigo-300">{c}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <p className="text-xs text-slate-500">Eye contact is an indicator, not a measurement: glasses and lighting affect it. The biased persona is a simulation for practising composure.</p>
    </div>
  );
}
