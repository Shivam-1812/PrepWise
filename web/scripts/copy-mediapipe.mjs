// Copies MediaPipe WASM runtime into /public so eye tracking works offline (no CDN at demo time).
import { cpSync, existsSync, mkdirSync } from "node:fs";

const from = "node_modules/@mediapipe/tasks-vision/wasm";
const to = "public/mediapipe/wasm";
if (existsSync(from)) {
  mkdirSync(to, { recursive: true });
  cpSync(from, to, { recursive: true });
  console.log("MediaPipe WASM copied to", to);
} else {
  console.warn("MediaPipe package not installed; skipping WASM copy.");
}
