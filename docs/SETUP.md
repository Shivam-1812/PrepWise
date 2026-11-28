# PrepWise prototype: setup and run

## Backend (FastAPI, port 8000)
```
cd api
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env        # then edit (see below)
.venv\Scripts\python -m uvicorn main:app --port 8000
.venv\Scripts\python -m pytest tests -q     # 22 tests, no network or API key needed
```

## Frontend (Next.js, port 3000)
```
cd web
npm install                    # postinstall copies the MediaPipe WASM into public/
npm run build && npm start     # or: npm run dev
```
`web/.env.example` -> `NEXT_PUBLIC_API_URL` (default http://localhost:8000).

## `api/.env` essentials
| Variable | Meaning |
|---|---|
| `LLM_PROVIDER` / `LLM_MODEL` / `*_API_KEY` | `openai`, `anthropic`, `gemini` or `mock`. With no key the app falls back to rule-based logic everywhere, so it always runs. |
| `LLM_CACHE` | `fallback` (default), `off`, or `prefer` (replay cached answers first; use for a rehearsed demo). |
| `CODE_RUNNER_PROVIDER` | `local` (subprocess on this machine, **not a sandbox**), `judge0` (needs `JUDGE0_API_KEY`), `mock` (always passes; tests only). |
| `APP_ENV` | `development` enables `POST /demo/seed`. |

## What runs without any keys
Everything. Without an LLM key: resume parsing, skill check, plan, question selection, scoring and report use the deterministic
fallbacks (the UI and API say `heuristic` / `template` / `bank` / `static` when a fallback was used). A live key upgrades
parsing, plan, per-answer evaluation + next questions, and code review.

## Browser notes
- Voice input needs Chrome (Web Speech API). Other browsers: type answers.
- Eye contact needs camera permission. Calibrate once (look at the screen centre for 3 s).
- Monaco loads from a CDN; if the network is slow use "plain editor" under the code panel.
