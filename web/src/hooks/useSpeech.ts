"use client";

import { useCallback, useEffect, useRef, useState } from "react";

/** Speak text with the browser's speech synthesis. Resolves when finished (or immediately if unsupported/muted). */
export function speak(text: string, opts: { muted?: boolean; rate?: number } = {}): Promise<void> {
  return new Promise((resolve) => {
    if (opts.muted || typeof window === "undefined" || !("speechSynthesis" in window)) return resolve();
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.rate = opts.rate ?? 1;
    u.onend = () => resolve();
    u.onerror = () => resolve();
    window.speechSynthesis.speak(u);
  });
}

export function stopSpeaking() {
  if (typeof window !== "undefined" && "speechSynthesis" in window) window.speechSynthesis.cancel();
}

type RecResult = { isFinal: boolean; 0: { transcript: string } };
type Rec = {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((e: { resultIndex: number; results: ArrayLike<RecResult> }) => void) | null;
  onerror: ((e: { error?: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
  abort: () => void;
};

export interface Utterance {
  transcript: string;
  durationSec: number;
  pauseCount: number;
}

const SILENCE_END_MS = 1500; // end of answer
const PAUSE_GAP_MS = 1000; // client-side proxy for a "thinking pause" inside an answer

/**
 * Browser speech recognition with silence-based end-of-answer.
 * `onUtterance` fires once per listen() with the transcript, spoken duration and pause count.
 */
export function useSpeechRecognition(onUtterance: (u: Utterance) => void, maxSeconds?: number) {
  const [supported, setSupported] = useState(false);
  const [listening, setListening] = useState(false);
  const [text, setText] = useState("");
  const recRef = useRef<Rec | null>(null);
  const finalRef = useRef("");
  const firstAt = useRef(0);
  const lastAt = useRef(0);
  const pauses = useRef(0);
  const silenceTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const maxTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const doneRef = useRef(false);
  const cbRef = useRef(onUtterance);
  cbRef.current = onUtterance;

  useEffect(() => {
    const w = window as unknown as Record<string, unknown>;
    setSupported(!!(w.SpeechRecognition || w.webkitSpeechRecognition));
  }, []);

  const clearTimers = () => {
    if (silenceTimer.current) clearTimeout(silenceTimer.current);
    if (maxTimer.current) clearTimeout(maxTimer.current);
  };

  const finish = useCallback(() => {
    if (doneRef.current) return;
    doneRef.current = true;
    clearTimers();
    const rec = recRef.current;
    recRef.current = null;
    try {
      rec?.stop();
    } catch {
      /* already stopped */
    }
    setListening(false);
    const transcript = finalRef.current.trim();
    const durationSec = firstAt.current ? Math.max(1, (lastAt.current - firstAt.current) / 1000) : 0;
    if (transcript) cbRef.current({ transcript, durationSec, pauseCount: pauses.current });
  }, []);

  const listen = useCallback(() => {
    const w = window as unknown as Record<string, new () => Rec>;
    const Ctor = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!Ctor) return false;
    finalRef.current = "";
    firstAt.current = 0;
    lastAt.current = 0;
    pauses.current = 0;
    doneRef.current = false;
    setText("");
    const rec = new Ctor();
    rec.continuous = true;
    rec.interimResults = true;
    rec.lang = "en-US";
    rec.onresult = (e) => {
      const now = Date.now();
      if (!firstAt.current) {
        firstAt.current = now;
        if (maxSeconds) maxTimer.current = setTimeout(finish, maxSeconds * 1000);
      } else if (now - lastAt.current > PAUSE_GAP_MS) {
        pauses.current += 1;
      }
      lastAt.current = now;
      let interim = "";
      let final = "";
      for (let i = 0; i < e.results.length; i++) {
        if (e.results[i].isFinal) final += e.results[i][0].transcript + " ";
        else interim += e.results[i][0].transcript;
      }
      finalRef.current = final + interim;
      setText(final + interim);
      if (silenceTimer.current) clearTimeout(silenceTimer.current);
      silenceTimer.current = setTimeout(finish, SILENCE_END_MS);
    };
    rec.onerror = () => finish();
    rec.onend = () => {
      if (!doneRef.current) finish();
    };
    recRef.current = rec;
    try {
      rec.start();
      setListening(true);
      return true;
    } catch {
      return false;
    }
  }, [finish, maxSeconds]);

  const stop = useCallback(() => finish(), [finish]);
  const abort = useCallback(() => {
    doneRef.current = true;
    clearTimers();
    try {
      recRef.current?.abort();
    } catch {
      /* ignore */
    }
    recRef.current = null;
    setListening(false);
  }, []);

  useEffect(() => () => abort(), [abort]);

  return { supported, listening, text, listen, stop, abort };
}
