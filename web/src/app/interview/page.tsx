"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Brain, Camera, ClipboardPaste, Eye, Loader2, Mic, MicOff, Send, Square, Volume2, VolumeX } from "lucide-react";
import { useAuth } from "@/components/AppShell";
import CodeRound from "@/components/CodeRound";
import { speak, stopSpeaking, useSpeechRecognition, Utterance } from "@/hooks/useSpeech";
import { useEyeTracking } from "@/hooks/useEyeTracking";
import {
  CodeRunResponse,
  endInterview,
  getLatestPlan,
  getSession,
  Level,
  logIntegrityEvent,
  PlanResponse,
  Question,
  sendTurn,
  SessionView,
  startInterview,
  TurnResponse,
} from "@/lib/interviewApi";

const SESSION_KEY = "prepwise_active_session";
const card = "rounded-2xl border border-slate-800 bg-slate-900/60 p-5";
const btn =
  "inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white";
const LEVEL_STYLE: Record<Level, string> = {
  Easy: "bg-emerald-500/15 text-emerald-300 border-emerald-500/40",
  Medium: "bg-amber-500/15 text-amber-300 border-amber-500/40",
  Hard: "bg-rose-500/15 text-rose-300 border-rose-500/40",
};
const FILLER_RE = /\b(um+|uh+|er+m?|like|basically|actually|literally|you know|i mean|sort of|kind of)\b/gi;
const BEHAVIOUR_TEXT: Record<string, string> = {
  harder_followup: "harder follow-up",
  rephrase_guide: "guided / rephrased question",
  hint_simpler: "hint plus simpler question",
  topic_switch: "topic switch",
};

function remember(id: string | null) {
  try {
    if (id) window.localStorage.setItem(SESSION_KEY, id);
    else window.localStorage.removeItem(SESSION_KEY);
  } catch {
    /* storage blocked: refresh-resume simply unavailable */
  }
}

export default function InterviewPage() {
  const { user, token } = useAuth();
  const router = useRouter();

  const [plan, setPlan] = useState<PlanResponse | null | undefined>(undefined);
  const [resumable, setResumable] = useState<SessionView | null>(null);
  const [session, setSession] = useState<SessionView | null>(null);
  const [question, setQuestion] = useState<Question | null>(null);
  const [consent, setConsent] = useState(false);
  const [useCamera, setUseCamera] = useState(true);
  const [useVoice, setUseVoice] = useState(true);
  const [muted, setMuted] = useState(false);
  const [camOn, setCamOn] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [typed, setTyped] = useState("");
  const [last, setLast] = useState<TurnResponse | null>(null);
  const [flash, setFlash] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [events, setEvents] = useState<Record<string, number>>({});
  const [codeRun, setCodeRun] = useState<CodeRunResponse | null>(null);
  const [ending, setEnding] = useState(false);

  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const sessionRef = useRef<SessionView | null>(null);
  sessionRef.current = session;
  const useVoiceRef = useRef(useVoice);
  useVoiceRef.current = useVoice;
  const mutedRef = useRef(muted);
  mutedRef.current = muted;

  const eye = useEyeTracking(videoRef, camOn && !!session);

  const persona = session?.persona ?? "friendly";
  const submitUtterance = useRef<(u: Utterance) => void>(() => undefined);
  const stt = useSpeechRecognition((u) => submitUtterance.current(u), persona === "interrupter" ? 40 : undefined);

  // ---- load plan + any resumable session ----
  useEffect(() => {
    if (!user || !token) return;
    getLatestPlan(token, user.id).then(setPlan).catch(() => setPlan(null));
    let id: string | null = null;
    try {
      id = window.localStorage.getItem(SESSION_KEY);
    } catch {
      id = null;
    }
    if (id) {
      getSession(token, id)
        .then((s) => (s.status === "active" ? setResumable(s) : remember(null)))
        .catch(() => remember(null));
    }
  }, [user, token]);

  // ---- timer ----
  useEffect(() => {
    if (!session) return;
    const t = setInterval(() => setElapsed((e) => e + 1), 1000);
    return () => clearInterval(t);
  }, [session?.session_id]); // eslint-disable-line react-hooks/exhaustive-deps

  // ---- cleanup camera / speech ----
  useEffect(
    () => () => {
      streamRef.current?.getTracks().forEach((t) => t.stop());
      stopSpeaking();
    },
    []
  );

  // ---- anti-cheat: paste + tab switch ----
  useEffect(() => {
    if (!session || !token) return;
    const id = session.session_id;
    const log = (type: "paste" | "tab_switch") =>
      logIntegrityEvent(token, id, type).then((r) => setEvents(r.counts)).catch(() => undefined);
    const onPaste = () => void log("paste");
    const onVis = () => document.visibilityState === "hidden" && void log("tab_switch");
    window.addEventListener("paste", onPaste);
    document.addEventListener("visibilitychange", onVis);
    return () => {
      window.removeEventListener("paste", onPaste);
      document.removeEventListener("visibilitychange", onVis);
    };
  }, [session?.session_id, token]); // eslint-disable-line react-hooks/exhaustive-deps

  const askQuestion = useCallback(
    async (q: Question) => {
      setQuestion(q);
      setTyped("");
      setCodeRun(null);
      eye.resetTurn();
      stt.abort();
      setSpeaking(true);
      await speak(q.text, { muted: mutedRef.current });
      setSpeaking(false);
      if (q.kind === "spoken" && useVoiceRef.current && stt.supported) stt.listen();
    },
    [eye, stt]
  );

  async function enableCamera() {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480 }, audio: false });
      streamRef.current = stream;
      setCamOn(true);
      requestAnimationFrame(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          void videoRef.current.play();
        }
      });
    } catch {
      setCamOn(false);
      setError("Camera unavailable, continuing without eye-contact tracking. Confidence is scored from speech only.");
    }
  }

  async function begin(existing?: SessionView) {
    if (!token) return;
    setBusy("Starting interview…");
    setError(null);
    try {
      const s = existing ?? (await startInterview(token, plan?.id));
      remember(s.session_id);
      setSession(s);
      setEvents(s.event_counts);
      setElapsed(0);
      setLast(null);
      if (useCamera) await enableCamera();
      setBusy(null);
      if (s.current_question) void askQuestion(s.current_question);
    } catch (e) {
      setBusy(null);
      setError((e as Error).message);
    }
  }

  const finish = useCallback(async () => {
    if (!token || !sessionRef.current) return;
    setEnding(true);
    stt.abort();
    stopSpeaking();
    try {
      const id = sessionRef.current.session_id;
      await endInterview(token, id);
      remember(null);
      streamRef.current?.getTracks().forEach((t) => t.stop());
      router.push(`/report?session=${id}`);
    } catch (e) {
      setEnding(false);
      setError((e as Error).message);
    }
  }, [token, router, stt]);

  const submit = useCallback(
    async (transcript: string, durationSec: number, pauseCount: number, typedAnswer: boolean) => {
      const s = sessionRef.current;
      if (!token || !s || busy) return;
      if (!transcript.trim()) {
        setError("Give an answer first (speak, or type it).");
        return;
      }
      setBusy("AI is thinking…");
      setError(null);
      stt.abort();
      const pct = typedAnswer ? null : eye.turnPct();
      try {
        const res = await sendTurn(token, {
          session_id: s.session_id,
          transcript,
          duration_sec: typedAnswer ? 0 : durationSec,
          eye_contact_pct: pct,
          pause_count: pauseCount,
          interrupted: persona === "interrupter" && !typedAnswer && durationSec >= 39,
        });
        setLast(res);
        if (res.transition.new !== res.transition.previous) {
          setFlash(true);
          setTimeout(() => setFlash(false), 1800);
        }
        setSession((prev) =>
          prev
            ? {
                ...prev,
                difficulty: res.difficulty,
                turn_index: prev.turn_index + 1,
                memory_applied: res.memory_applied,
                transcript: [
                  ...prev.transcript,
                  {
                    turn_index: res.turn_index,
                    round: prev.current_question?.round ?? "",
                    question: question?.text ?? "",
                    answer: transcript,
                    score: res.evaluation.score,
                    difficulty: res.transition.previous,
                    correct: res.evaluation.correct,
                    feedback: res.evaluation.feedback,
                  },
                ],
                current_question: res.next_question,
              }
            : prev
        );
        setTyped("");
        setBusy(null);
        if (res.done || !res.next_question) await finish();
        else void askQuestion(res.next_question);
      } catch (e) {
        setBusy(null);
        setError((e as Error).message);
      }
    },
    [token, busy, stt, eye, persona, question, finish, askQuestion]
  );

  submitUtterance.current = (u) => void submit(u.transcript, u.durationSec, u.pauseCount, false);

  const liveText = stt.listening ? stt.text : typed;
  const liveFillers = useMemo(() => {
    const words = liveText.trim().split(/\s+/).filter(Boolean).length;
    const count = (liveText.match(FILLER_RE) || []).length;
    return { count, per100: words ? Math.round((count / words) * 100) : 0 };
  }, [liveText]);

  // ================= render =================
  if (!user || !token) {
    return (
      <div className={card}>
        <h1 className="text-2xl font-bold">Live Interview</h1>
        <p className="mt-2 text-sm text-slate-400">Use “Demo Sign In” (top right) to get started.</p>
      </div>
    );
  }

  if (ending) {
    return (
      <div className={card + " flex items-center gap-3"}>
        <Loader2 className="h-5 w-5 animate-spin text-indigo-400" />
        <div>
          <div className="font-medium">Generating your report…</div>
          <div className="text-sm text-slate-400">Scoring technical, communication and confidence, and building your Failure Replay.</div>
        </div>
      </div>
    );
  }

  if (!session) {
    return (
      <div className="space-y-6 max-w-3xl">
        <h1 className="text-2xl font-bold">Live Interview</h1>
        {error && (
          <div role="alert" className="rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-300">
            {error}
          </div>
        )}
        {plan === undefined ? (
          <div className="text-sm text-slate-400">Loading your plan…</div>
        ) : plan === null ? (
          <div className={card}>
            <p className="text-sm text-slate-300">No plan yet. Choose a company, role and persona first.</p>
            <Link href="/planner" className={btn + " mt-3"}>
              Go to Planner
            </Link>
          </div>
        ) : (
          <div className={card + " space-y-4"}>
            <div>
              <h2 className="font-semibold">
                {plan.company} · {plan.role}
              </h2>
              <p className="text-sm text-slate-400">
                {plan.persona} interviewer · rounds: {plan.rounds.join(" → ")} · {plan.session_config.question_budget} questions
              </p>
            </div>
            {plan.persona === "biased" && (
              <p className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-200">
                Simulation only: this interviewer role-plays an unfair, skeptical interviewer to help you practise composure.
              </p>
            )}
            <div className="rounded-lg border border-slate-800 bg-slate-950/50 p-4 space-y-3 text-sm">
              <div className="font-medium">Consent &amp; devices</div>
              <p className="text-slate-400">
                Your microphone converts speech to text in your browser. Your camera is analysed in your browser to estimate eye contact. Video and
                audio are never uploaded or stored; only transcript text and numbers (eye-contact %, pause counts) are sent to the server.
              </p>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={useCamera} onChange={(e) => setUseCamera(e.target.checked)} /> Use camera for eye-contact tracking
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={useVoice} onChange={(e) => setUseVoice(e.target.checked)} /> Answer by voice (Chrome recommended; you can always type)
              </label>
              <label className="flex items-center gap-2 font-medium">
                <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} /> I understand and consent
              </label>
            </div>
            <div className="flex flex-wrap gap-3">
              <button className={btn} disabled={!consent || !!busy} onClick={() => void begin()}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                {busy ?? "Start interview"}
              </button>
              {resumable && (
                <button
                  className={btn + " !bg-slate-700 hover:!bg-slate-600"}
                  disabled={!consent || !!busy}
                  onClick={() => void begin(resumable)}
                >
                  Resume unfinished interview (question {resumable.turn_index + 1})
                </button>
              )}
            </div>
          </div>
        )}
      </div>
    );
  }

  const mins = String(Math.floor(elapsed / 60)).padStart(2, "0");
  const secs = String(elapsed % 60).padStart(2, "0");
  const turnNo = Math.min(session.turn_index + 1, session.question_budget);
  const isCoding = question?.kind === "coding";
  const eyePct = eye.livePct;

  return (
    <div className="space-y-4">
      {/* top bar */}
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex gap-1" aria-label="Rounds">
          {session.schedule.map((r, i) => (
            <span
              key={i}
              title={r}
              className={`px-2 py-0.5 rounded text-xs border ${
                i === session.turn_index ? "bg-indigo-500/20 border-indigo-400 text-indigo-200" : i < session.turn_index ? "border-slate-700 text-slate-500" : "border-slate-800 text-slate-600"
              }`}
            >
              {r[0]}
            </span>
          ))}
        </div>
        <span className="text-sm text-slate-300">
          Q {turnNo}/{session.question_budget} · {question?.round}
        </span>
        <span
          data-testid="difficulty-badge"
          className={`px-3 py-1 rounded-full text-xs font-semibold border transition-all ${LEVEL_STYLE[session.difficulty]} ${flash ? "scale-125 ring-2 ring-white/40" : ""}`}
        >
          {session.difficulty}
        </span>
        <span className="font-mono text-sm text-slate-400">{mins}:{secs}</span>
        {(events.paste || events.tab_switch) && (
          <span className="inline-flex items-center gap-1 text-xs text-amber-300">
            <ClipboardPaste className="h-3.5 w-3.5" /> paste {events.paste ?? 0} · tab switch {events.tab_switch ?? 0}
          </span>
        )}
        <button className="ml-auto text-slate-400 hover:text-white" onClick={() => setMuted((m) => !m)} aria-label={muted ? "Unmute interviewer" : "Mute interviewer"}>
          {muted ? <VolumeX className="h-5 w-5" /> : <Volume2 className="h-5 w-5" />}
        </button>
        <button className="text-xs px-3 py-1.5 rounded-lg border border-slate-700 hover:bg-slate-800" onClick={() => void finish()} disabled={session.turn_index === 0}>
          End &amp; get report
        </button>
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-300">
          {error}
        </div>
      )}
      {session.persona === "biased" && (
        <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
          Simulation: this interviewer is role-playing an unfair, skeptical interviewer. It is not feedback about you.
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2 space-y-4">
          {/* interviewer */}
          <div className={card + " space-y-3"}>
            <div className="flex items-center gap-3">
              <div className={`h-12 w-12 rounded-full bg-indigo-500/20 border border-indigo-400/50 flex items-center justify-center ${speaking ? "animate-pulse" : ""}`}>
                <Brain className="h-6 w-6 text-indigo-300" />
              </div>
              <div className="flex items-end gap-0.5 h-6" aria-hidden>
                {[0, 1, 2, 3, 4].map((i) => (
                  <span
                    key={i}
                    className={`w-1 rounded bg-indigo-400 ${speaking ? "animate-bounce" : ""}`}
                    style={{ height: speaking ? 8 + ((i * 7) % 14) : 4, animationDelay: `${i * 90}ms` }}
                  />
                ))}
              </div>
              <div className="text-xs text-slate-400 capitalize">{session.persona} interviewer · {session.company}</div>
            </div>
            <p className="text-lg leading-relaxed" data-testid="question-text">
              {question?.text}
            </p>
            {session.memory_applied.length > 0 && (
              <p className="text-xs text-violet-300">Memory: this question targets a past weakness ({session.memory_applied.join(", ")}).</p>
            )}
          </div>

          {/* coding */}
          {isCoding && question?.problem && (
            <div className={card}>
              <CodeRound
                token={token}
                sessionId={session.session_id}
                problem={question.problem}
                onRun={(res) => {
                  setCodeRun(res);
                  void speak(res.followup_question, { muted: mutedRef.current }).then(() => {
                    if (useVoiceRef.current && stt.supported) stt.listen();
                  });
                }}
              />
              {codeRun && <p className="mt-3 text-sm text-indigo-200">Interviewer: “{codeRun.followup_question}”</p>}
            </div>
          )}

          {/* answer */}
          <div className={card + " space-y-3"}>
            <div className="flex items-center justify-between text-sm">
              <span className="font-medium">{isCoding ? "Explain your approach" : "Your answer"}</span>
              <span className="text-xs text-slate-400">
                {speaking ? "Interviewer speaking…" : stt.listening ? "● Listening (1.5 s of silence ends your answer)" : "Type, or press the mic"}
              </span>
            </div>
            <textarea
              value={stt.listening ? stt.text : typed}
              onChange={(e) => {
                if (stt.listening) stt.abort();
                setTyped(e.target.value);
              }}
              rows={4}
              disabled={!!busy || (isCoding && !codeRun)}
              placeholder={isCoding && !codeRun ? "Run your code first, then explain your approach." : "Speak, or type your answer here (always works if the microphone fails)."}
              className="w-full rounded-lg bg-slate-950 border border-slate-700 p-3 text-sm disabled:opacity-50"
              aria-label="Answer"
            />
            <div className="flex flex-wrap items-center gap-3">
              {stt.supported && useVoice && (
                stt.listening ? (
                  <button className={btn + " !bg-red-600 hover:!bg-red-500"} onClick={() => stt.stop()}>
                    <Square className="h-4 w-4" /> Done speaking
                  </button>
                ) : (
                  <button
                    className={btn + " !bg-slate-700 hover:!bg-slate-600"}
                    disabled={!!busy || speaking || (isCoding && !codeRun)}
                    onClick={() => stt.listen()}
                  >
                    <Mic className="h-4 w-4" /> Speak
                  </button>
                )
              )}
              {(!stt.supported || !useVoice) && (
                <span className="inline-flex items-center gap-1 text-xs text-slate-400">
                  <MicOff className="h-3.5 w-3.5" /> Voice off: typed mode
                </span>
              )}
              <button className={btn} disabled={!!busy || !typed.trim() || stt.listening} onClick={() => void submit(typed, 0, 0, true)}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
                {busy ?? "Submit answer"}
              </button>
            </div>
          </div>
        </div>

        {/* right rail */}
        <div className="space-y-4">
          <div className={card + " space-y-3"}>
            <div className="relative aspect-video rounded-lg bg-slate-950 overflow-hidden border border-slate-800">
              <video ref={videoRef} muted playsInline className="h-full w-full object-cover -scale-x-100" />
              {!camOn && (
                <div className="absolute inset-0 flex items-center justify-center text-xs text-slate-500">
                  <Camera className="h-4 w-4 mr-1" /> Camera off
                </div>
              )}
            </div>
            {camOn && (
              <div className="text-xs space-y-2">
                {eye.status === "loading" && <div className="text-slate-400">Loading eye tracking…</div>}
                {eye.status === "error" && <div className="text-amber-300">Eye tracking unavailable; confidence uses speech only.</div>}
                {eye.status === "needs-calibration" && (
                  <button className={btn + " !py-1 !text-xs"} onClick={eye.calibrate}>
                    Calibrate (look at the screen centre for 3 s)
                  </button>
                )}
                {eye.status === "calibrating" && <div className="text-indigo-300">Calibrating… look at the middle of the screen.</div>}
                {eye.status === "no-face" && <div className="text-amber-300">No face detected; check lighting and position.</div>}
                {eye.status === "ready" && (
                  <button className="underline text-slate-400" onClick={eye.calibrate}>
                    Recalibrate
                  </button>
                )}
              </div>
            )}
            <Meter label="Eye contact (indicator, last 10 s)" icon={<Eye className="h-3.5 w-3.5" />} value={eyePct} good={(v) => v >= 60} suffix="%" />
            <Meter label={`Filler words (${liveFillers.count} so far)`} value={liveText ? liveFillers.per100 : null} max={15} good={(v) => v <= 4} suffix=" /100 words" />
          </div>

          {last && (
            <div className={card + " space-y-1 text-sm"}>
              <div className="flex items-center justify-between">
                <span className="font-medium">Last answer</span>
                <span className={last.evaluation.correct === "true" ? "text-emerald-400" : last.evaluation.correct === "partial" ? "text-amber-300" : "text-red-400"}>
                  {last.evaluation.score.toFixed(1)}/10 · {last.evaluation.correct === "true" ? "correct" : last.evaluation.correct}
                </span>
              </div>
              <p className="text-slate-300">{last.evaluation.feedback}</p>
              <p className="text-xs text-slate-400">
                Difficulty {last.transition.previous} → {last.transition.new} ({BEHAVIOUR_TEXT[last.transition.behaviour] ?? last.transition.behaviour})
                {!last.confident && " · hesitant delivery held the level"}
              </p>
            </div>
          )}

          {session.transcript.length > 0 && (
            <div className={card + " space-y-2 max-h-80 overflow-y-auto"}>
              <div className="text-sm font-medium">Transcript</div>
              {session.transcript.map((t) => (
                <div key={t.turn_index} className="text-xs space-y-0.5">
                  <div className="text-indigo-300">Q{t.turn_index + 1}: {t.question}</div>
                  <div className="text-slate-300">A: {t.answer}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function Meter({
  label,
  value,
  max = 100,
  good,
  suffix,
  icon,
}: {
  label: string;
  value: number | null;
  max?: number;
  good: (v: number) => boolean;
  suffix: string;
  icon?: React.ReactNode;
}) {
  const pct = value === null ? 0 : Math.min(100, (value / max) * 100);
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between text-xs text-slate-400">
        <span className="flex items-center gap-1">{icon}{label}</span>
        <span>{value === null ? "–" : `${value}${suffix}`}</span>
      </div>
      <div className="h-2 rounded bg-slate-800 overflow-hidden" role="meter" aria-valuenow={value ?? 0} aria-valuemin={0} aria-valuemax={max}>
        <div className={`h-full transition-all ${value !== null && good(value) ? "bg-emerald-500" : "bg-amber-500"}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}
