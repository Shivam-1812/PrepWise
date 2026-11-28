"use client";

import { RefObject, useCallback, useEffect, useRef, useState } from "react";

/**
 * Client-side eye-contact estimate using MediaPipe Face Landmarker (~5 fps).
 * Iris position relative to the eye corners gives gaze; head yaw is checked via the nose.
 * Only numbers leave the browser, never video. Treat the output as an indicator, not a measurement.
 */
export type EyeStatus = "off" | "loading" | "needs-calibration" | "calibrating" | "ready" | "no-face" | "error";

const FPS = 5;
const CALIBRATION_MS = 3000;
const GAZE_TOL_X = 0.12;
const GAZE_TOL_Y = 0.22;
const YAW_TOL = 0.14;

interface Pt {
  x: number;
  y: number;
}
interface Pose {
  gx: number;
  gy: number;
  yaw: number;
}

function ratio(v: number, a: number, b: number) {
  const d = b - a;
  return Math.abs(d) < 1e-6 ? 0.5 : (v - a) / d;
}

function pose(lm: Pt[]): Pose | null {
  if (lm.length < 478) return null; // iris landmarks missing
  const gxL = ratio(lm[468].x, lm[33].x, lm[133].x);
  const gxR = ratio(lm[473].x, lm[362].x, lm[263].x);
  const gyL = ratio(lm[468].y, lm[159].y, lm[145].y);
  const gyR = ratio(lm[473].y, lm[386].y, lm[374].y);
  const yaw = ratio(lm[1].x, lm[234].x, lm[454].x) - 0.5;
  return { gx: (gxL + gxR) / 2, gy: (gyL + gyR) / 2, yaw };
}

export function useEyeTracking(videoRef: RefObject<HTMLVideoElement>, enabled: boolean) {
  const [status, setStatus] = useState<EyeStatus>("off");
  const [livePct, setLivePct] = useState<number | null>(null);
  const landmarkerRef = useRef<{ detectForVideo: (v: HTMLVideoElement, t: number) => { faceLandmarks: Pt[][] }; close: () => void } | null>(null);
  const baseline = useRef<Pose | null>(null);
  const calib = useRef<Pose[]>([]);
  const calibratingUntil = useRef(0);
  const turn = useRef({ total: 0, looking: 0 });
  const session = useRef({ total: 0, looking: 0 });
  const recent = useRef<boolean[]>([]);
  const statusRef = useRef<EyeStatus>("off");

  const set = (s: EyeStatus) => {
    statusRef.current = s;
    setStatus(s);
  };

  useEffect(() => {
    if (!enabled) {
      set("off");
      return;
    }
    let cancelled = false;
    let timer: ReturnType<typeof setInterval> | null = null;
    set("loading");

    (async () => {
      try {
        const vision = await import("@mediapipe/tasks-vision");
        const fileset = await vision.FilesetResolver.forVisionTasks("/mediapipe/wasm");
        const lm = await vision.FaceLandmarker.createFromOptions(fileset, {
          baseOptions: { modelAssetPath: "/models/face_landmarker.task" },
          runningMode: "VIDEO",
          numFaces: 1,
        });
        if (cancelled) {
          lm.close();
          return;
        }
        landmarkerRef.current = lm as unknown as typeof landmarkerRef.current;
        set(baseline.current ? "ready" : "needs-calibration");

        timer = setInterval(() => {
          const video = videoRef.current;
          const model = landmarkerRef.current;
          if (!video || !model || video.readyState < 2) return;
          let result;
          try {
            result = model.detectForVideo(video, performance.now());
          } catch {
            return;
          }
          const face = result.faceLandmarks?.[0];
          const p = face ? pose(face) : null;
          const st = statusRef.current;

          if (!p) {
            if (st === "ready") set("no-face");
            if (baseline.current) {
              // face absent or looking away entirely counts as not making eye contact
              turn.current.total += 1;
              session.current.total += 1;
              recent.current.push(false);
            }
            return;
          }
          if (st === "no-face") set("ready");

          if (st === "calibrating") {
            calib.current.push(p);
            if (Date.now() >= calibratingUntil.current && calib.current.length >= 5) {
              const n = calib.current.length;
              baseline.current = {
                gx: calib.current.reduce((s, q) => s + q.gx, 0) / n,
                gy: calib.current.reduce((s, q) => s + q.gy, 0) / n,
                yaw: calib.current.reduce((s, q) => s + q.yaw, 0) / n,
              };
              set("ready");
            }
            return;
          }
          const b = baseline.current;
          if (!b) return;
          const looking =
            Math.abs(p.gx - b.gx) < GAZE_TOL_X && Math.abs(p.gy - b.gy) < GAZE_TOL_Y && Math.abs(p.yaw - b.yaw) < YAW_TOL;
          turn.current.total += 1;
          session.current.total += 1;
          if (looking) {
            turn.current.looking += 1;
            session.current.looking += 1;
          }
          recent.current.push(looking);
          if (recent.current.length > FPS * 10) recent.current.shift();
          setLivePct(Math.round((recent.current.filter(Boolean).length / recent.current.length) * 100));
        }, 1000 / FPS);
      } catch {
        if (!cancelled) set("error");
      }
    })();

    return () => {
      cancelled = true;
      if (timer) clearInterval(timer);
      landmarkerRef.current?.close();
      landmarkerRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled]);

  /** Look at the screen centre for 3 seconds so glasses/lighting/camera position are accounted for. */
  const calibrate = useCallback(() => {
    calib.current = [];
    baseline.current = null;
    calibratingUntil.current = Date.now() + CALIBRATION_MS;
    set("calibrating");
  }, []);

  const resetTurn = useCallback(() => {
    turn.current = { total: 0, looking: 0 };
  }, []);

  /** Eye-contact % for the answer just given, or null if tracking produced no usable frames. */
  const turnPct = useCallback((): number | null => {
    const { total, looking } = turn.current;
    return total >= 3 && baseline.current ? Math.round((looking / total) * 100) : null;
  }, []);

  const sessionPct = (): number | null =>
    session.current.total >= 3 ? Math.round((session.current.looking / session.current.total) * 100) : null;

  return { status, livePct, calibrate, resetTurn, turnPct, sessionPct };
}
