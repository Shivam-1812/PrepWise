"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, FileUp, Linkedin, Loader2, Mic, Square } from "lucide-react";
import { useAuth } from "@/components/AppShell";
import {
  getProfile,
  importLinkedIn,
  ProfileResponse,
  submitBaseline,
  uploadResume,
} from "@/lib/api";

const card = "rounded-2xl border border-slate-800 bg-slate-900/60 p-6";
const btn =
  "inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white";

const BASELINE_PROMPT =
  "Tell me about yourself: your background, a project you are proud of, and what you want to do next.";

export default function ProfilePage() {
  const { user, token } = useAuth();
  const [profile, setProfile] = useState<ProfileResponse | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [linkedinText, setLinkedinText] = useState("");

  useEffect(() => {
    if (!user || !token) return;
    getProfile(token, user.id).then(setProfile).catch((e) => setError(e.message));
  }, [user, token]);

  async function run(label: string, fn: () => Promise<ProfileResponse>) {
    setBusy(label);
    setError(null);
    try {
      setProfile(await fn());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  }

  if (!user || !token) {
    return (
      <div className={card}>
        <h1 className="text-2xl font-bold">Profile, Resume &amp; Baseline</h1>
        <p className="mt-2 text-sm text-slate-400">Use “Demo Sign In” (top right) to get started.</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Profile, Resume &amp; Baseline</h1>
        <p className="text-sm text-slate-400">
          Upload a resume or paste LinkedIn text. We extract your profile, check claimed skills against your
          projects, then score a short baseline answer.
        </p>
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-3 text-sm text-red-300">
          {error}
        </div>
      )}

      <div className="grid gap-6 md:grid-cols-2">
        <div className={card + " space-y-3"}>
          <h2 className="font-semibold flex items-center gap-2">
            <FileUp className="h-4 w-4 text-indigo-400" /> Resume PDF
          </h2>
          <input
            type="file"
            accept="application/pdf,.pdf"
            disabled={!!busy}
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) run("resume", () => uploadResume(token, file));
              e.target.value = "";
            }}
            className="block w-full text-sm text-slate-300 file:mr-3 file:rounded-lg file:border-0 file:bg-slate-800 file:px-3 file:py-2 file:text-slate-200"
          />
          {busy === "resume" && <Working text="AI is reading your resume…" />}
        </div>

        <div className={card + " space-y-3"}>
          <h2 className="font-semibold flex items-center gap-2">
            <Linkedin className="h-4 w-4 text-indigo-400" /> Import from LinkedIn
          </h2>
          <textarea
            value={linkedinText}
            onChange={(e) => setLinkedinText(e.target.value)}
            rows={4}
            placeholder="Paste your LinkedIn profile text (About, Experience, Skills…)"
            className="w-full rounded-lg bg-slate-950 border border-slate-700 p-3 text-sm"
          />
          <div className="flex flex-wrap items-center gap-3">
            <button
              className={btn}
              disabled={!!busy || linkedinText.trim().length < 30}
              onClick={() => run("linkedin", () => importLinkedIn(token, { text: linkedinText }))}
            >
              Import from LinkedIn
            </button>
            <label className="text-xs text-slate-400">
              or PDF export:{" "}
              <input
                type="file"
                accept="application/pdf,.pdf"
                disabled={!!busy}
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) run("linkedin", () => importLinkedIn(token, { file }));
                  e.target.value = "";
                }}
                className="text-xs"
              />
            </label>
          </div>
          {busy === "linkedin" && <Working text="AI is reading your profile…" />}
        </div>
      </div>

      {profile && (
        <>
          <ParsedCard profile={profile} />
          <SkillCard profile={profile} />
          <BaselineCard
            profile={profile}
            busy={busy === "baseline"}
            onSubmit={(text, dur) => run("baseline", () => submitBaseline(token, text, dur))}
          />
        </>
      )}
    </div>
  );
}

function Working({ text }: { text: string }) {
  return (
    <div className="flex items-center gap-2 text-sm text-indigo-300">
      <Loader2 className="h-4 w-4 animate-spin" /> {text}
    </div>
  );
}

function ParsedCard({ profile }: { profile: ProfileResponse }) {
  const p = profile.parsed;
  return (
    <div className={card + " space-y-4"}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg font-semibold">{p.name || "Candidate"}</h2>
        <span className="text-xs text-slate-500">
          {p.email} · parsed by {profile.skill_check.parsed_by}
        </span>
      </div>
      {p.summary && <p className="text-sm text-slate-300">{p.summary}</p>}
      <Section title="Experience" empty={!p.experience.length}>
        {p.experience.map((e, i) => (
          <li key={i}>
            <span className="font-medium">{[e.role, e.company].filter(Boolean).join(" · ")}</span>
            {e.duration && <span className="text-slate-500"> ({e.duration})</span>}
            {e.description && <div className="text-slate-400">{e.description}</div>}
          </li>
        ))}
      </Section>
      <Section title="Projects" empty={!p.projects.length}>
        {p.projects.map((pr, i) => (
          <li key={i}>
            <span className="font-medium">{pr.name}</span>
            {pr.tech.length > 0 && <span className="text-slate-500"> — {pr.tech.join(", ")}</span>}
            {pr.description && <div className="text-slate-400">{pr.description}</div>}
          </li>
        ))}
      </Section>
      <Section title="Education" empty={!p.education.length}>
        {p.education.map((e, i) => (
          <li key={i}>{[e.degree, e.school, e.year].filter(Boolean).join(", ")}</li>
        ))}
      </Section>
    </div>
  );
}

function Section({ title, empty, children }: { title: string; empty: boolean; children: React.ReactNode }) {
  return (
    <div>
      <div className="text-xs font-mono uppercase text-indigo-400 mb-1">{title}</div>
      {empty ? <div className="text-sm text-slate-500">Nothing found.</div> : <ul className="space-y-2 text-sm">{children}</ul>}
    </div>
  );
}

function SkillCard({ profile }: { profile: ProfileResponse }) {
  const { skills, flagged, checked_by } = profile.skill_check;
  const flaggedNames = new Set(flagged.map((f) => f.skill));
  return (
    <div className={card + " space-y-3"}>
      <h2 className="font-semibold">Skill claims check</h2>
      {skills.length === 0 ? (
        <p className="text-sm text-slate-500">No skills were found on this profile.</p>
      ) : (
        <>
          <p className="text-sm text-slate-400">
            {flagged.length === 0
              ? "Every claimed skill is backed by a project or experience entry."
              : `${flagged.length} of ${skills.length} claimed skills have weak or no evidence — expect probing questions on these.`}{" "}
            <span className="text-slate-600">(checked by {checked_by})</span>
          </p>
          <ul className="grid gap-2 sm:grid-cols-2">
            {skills.map((s) => {
              const bad = flaggedNames.has(s.skill);
              return (
                <li
                  key={s.skill}
                  className={`rounded-lg border px-3 py-2 text-sm ${
                    bad ? "border-amber-500/40 bg-amber-500/10" : "border-slate-800 bg-slate-950/40"
                  }`}
                >
                  <div className="flex items-center gap-2 font-medium">
                    {bad ? (
                      <AlertTriangle className="h-4 w-4 text-amber-400" />
                    ) : (
                      <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                    )}
                    {s.skill}
                    <span className="ml-auto text-xs uppercase text-slate-500">{s.depth}</span>
                  </div>
                  {s.note && <div className="text-xs text-slate-400 mt-1">{s.note}</div>}
                </li>
              );
            })}
          </ul>
        </>
      )}
    </div>
  );
}

type SpeechRecognitionLike = {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((e: { resultIndex: number; results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }> }) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
};

function BaselineCard({
  profile,
  busy,
  onSubmit,
}: {
  profile: ProfileResponse;
  busy: boolean;
  onSubmit: (text: string, durationSec?: number) => void;
}) {
  const [text, setText] = useState("");
  const [recording, setRecording] = useState(false);
  const [micSupported, setMicSupported] = useState(false);
  const recRef = useRef<SpeechRecognitionLike | null>(null);
  const startedAt = useRef<number>(0);
  const [spokenSec, setSpokenSec] = useState<number | undefined>(undefined);
  const finalText = useRef("");

  useEffect(() => {
    const w = window as unknown as Record<string, unknown>;
    setMicSupported(!!(w.SpeechRecognition || w.webkitSpeechRecognition));
  }, []);

  const stop = useCallback(() => {
    recRef.current?.stop();
    setRecording(false);
  }, []);

  function start() {
    const w = window as unknown as Record<string, new () => SpeechRecognitionLike>;
    const Ctor = w.SpeechRecognition || w.webkitSpeechRecognition;
    const rec = new Ctor();
    rec.continuous = true;
    rec.interimResults = true;
    rec.lang = "en-US";
    finalText.current = "";
    rec.onresult = (e) => {
      let interim = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const r = e.results[i];
        if (r.isFinal) finalText.current += r[0].transcript + " ";
        else interim += r[0].transcript;
      }
      setText(finalText.current + interim);
    };
    rec.onerror = () => setRecording(false);
    rec.onend = () => {
      setSpokenSec((Date.now() - startedAt.current) / 1000);
      setRecording(false);
    };
    startedAt.current = Date.now();
    setSpokenSec(undefined);
    rec.start();
    recRef.current = rec;
    setRecording(true);
  }

  const fb = profile.baseline_feedback;
  const words = text.trim().split(/\s+/).filter(Boolean).length;
  return (
    <div className={card + " space-y-3"}>
      <h2 className="font-semibold">Baseline communication check</h2>
      <p className="text-sm text-slate-300">“{BASELINE_PROMPT}”</p>
      <textarea
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setSpokenSec(undefined); // edited text no longer matches recorded timing
        }}
        rows={5}
        placeholder="Speak with the mic, or type your answer (2–3 minutes of speech is ideal)."
        className="w-full rounded-lg bg-slate-950 border border-slate-700 p-3 text-sm"
      />
      <div className="flex flex-wrap items-center gap-3">
        {micSupported &&
          (recording ? (
            <button className={btn + " !bg-red-600 hover:!bg-red-500"} onClick={stop}>
              <Square className="h-4 w-4" /> Stop
            </button>
          ) : (
            <button className={btn + " !bg-slate-700 hover:!bg-slate-600"} onClick={start} disabled={busy}>
              <Mic className="h-4 w-4" /> Speak
            </button>
          ))}
        <button className={btn} disabled={busy || recording || words < 15} onClick={() => onSubmit(text, spokenSec)}>
          Score my answer
        </button>
        <span className="text-xs text-slate-500">
          {words} words{!micSupported && " · mic dictation needs Chrome; typed answers are scored on text only"}
        </span>
        {busy && <Working text="Scoring…" />}
      </div>

      {profile.baseline_score !== null && (
        <div className="rounded-xl border border-slate-800 bg-slate-950/50 p-4 space-y-2">
          <div className="text-3xl font-bold text-indigo-300">
            {profile.baseline_score.toFixed(0)}
            <span className="text-base text-slate-500"> / 100 baseline</span>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-sm">
            <Stat label="Fluency" value={fb.fluency} />
            <Stat label="Vocabulary" value={fb.vocabulary} />
            <Stat label="Filler control" value={fb.filler_score} />
            <Stat label="Pace (wpm)" value={fb.words_per_minute ?? "n/a"} />
          </div>
          <ul className="list-disc pl-5 text-sm text-slate-400">
            {(fb.tips ?? []).map((t, i) => (
              <li key={i}>{t}</li>
            ))}
          </ul>
          <div className="text-xs text-slate-600">Scored on: {fb.scored_on}</div>
        </div>
      )}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: number | string | undefined }) {
  return (
    <div className="rounded-lg bg-slate-900 px-3 py-2">
      <div className="text-xs text-slate-500">{label}</div>
      <div className="font-semibold">{value ?? "–"}</div>
    </div>
  );
}
