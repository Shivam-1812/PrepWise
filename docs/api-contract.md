# PrepWise Prototype API Contract (Phase 0 Baseline + Planned Endpoints)

Base URL: `http://localhost:8000`

## Phase 0 Implemented Endpoints

### `GET /health`
Returns backend status, database connectivity, and active providers.
Response `200`:
```json
{
  "status": "ok",
  "app": "prepwise-api",
  "database": "connected",
  "providers": {
    "llm": "mock",
    "stt": "mock",
    "tts": "browser",
    "code_runner": "mock",
    "storage": "local"
  }
}
```

### `POST /auth/demo-login`
Signs in as the configured demo candidate (or returns existing user).
Request:
```json
{
  "email": "alex.chen@prepwise.dev",
  "name": "Alex Chen"
}
```
Response `200`:
```json
{
  "user": {
    "id": "usr_demo_001",
    "email": "alex.chen@prepwise.dev",
    "name": "Alex Chen",
    "created_at": "2026-11-28T03:00:00Z"
  },
  "token": "demo-token-usr_demo_001"
}
```

### `POST /health/llm-test`
Executes a minimal test call through `LLMClient` to verify connectivity/fallback.
Request:
```json
{
  "prompt": "Reply with 'PrepWise LLM ready' and one short tip."
}
```
Response `200`:
```json
{
  "provider": "openai",
  "model": "gpt-4o-mini",
  "used_fallback": false,
  "reply": "..."
}
```

---

## Planned Endpoints (Phases 1–7)

- **Phase 1 (Profile & Resume)**:
  - `POST /profile/resume` — Upload resume PDF, parse structured profile + skill truthfulness check
  - `POST /profile/linkedin` — Parse pasted LinkedIn text or exported PDF
  - `GET /profile/{user_id}` — Get stored profile, flagged skills, baseline score
  - `POST /profile/baseline` — Submit baseline chat transcript/text for fluency scoring
- **Phase 2 (Planner)**:
  - `POST /planner/generate` — Generate day-by-day prep plan + round config
  - `GET /planner/{user_id}` — Retrieve latest prep plan
- **Phase 3 & 4 (Live Interview & Coding)**:
  - `POST /interview/start` — Initialize session (with top weaknesses injected)
  - `POST /interview/turn` — Submit candidate answer + telemetry, get next question & evaluation
  - `POST /interview/code/run` — Execute code via `CodeRunner` (Judge0) and review
  - `POST /interview/end` — Finalize session, run analysis & memory updates
- **Phase 5–7 (Analysis, Memory & Report)**:
  - `GET /report/{session_id}` — Get IRS, radar metrics, Failure Replay, roadmap
  - `GET /report/{session_id}/pdf` — Download WeasyPrint PDF report
  - `GET /memory/{user_id}` — Get recurring weaknesses panel
