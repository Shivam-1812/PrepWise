export default function ProfilePage() {
  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-8 space-y-3">
      <div className="text-xs font-mono uppercase text-indigo-400">Phase 1 Target</div>
      <h1 className="text-2xl font-bold">Profile, Resume & Baseline Chat</h1>
      <p className="text-sm text-slate-400 max-w-2xl">
        Coming in Phase 1: PDF resume upload (`pdfplumber`), LinkedIn text/PDF import, LLM skill
        truthfulness &amp; depth check, and a 2–3 minute baseline communication assessment.
      </p>
    </div>
  );
}
