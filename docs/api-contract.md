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

## Phase 1 Implemented Endpoints (Profile, Resume, Baseline)

All require `Authorization: Bearer <token>` from `/auth/demo-login`. Errors return `{"detail": "<message>"}`:
401 not signed in, 400 no input, 413 file > 5 MB, 415 not a PDF, 422 unreadable PDF / answer too short,
403 other user's profile, 404 no profile yet, 409 baseline before profile.

One profile per user; re-uploading replaces it and resets the baseline.

### `POST /profile/resume` (multipart: `file` = PDF)
### `POST /profile/linkedin` (multipart: `text` = pasted profile text, or `file` = LinkedIn PDF export)
Response `200` (same shape for `GET /profile/{user_id}` and `POST /profile/baseline`):
```json
{
  "id": "prf_ab12cd34ef",
  "user_id": "usr_...",
  "source_type": "resume_pdf | linkedin_pdf | linkedin_text",
  "parsed": {
    "name": "", "email": "", "summary": "",
    "education": [{"school": "", "degree": "", "year": ""}],
    "experience": [{"company": "", "role": "", "duration": "", "description": ""}],
    "skills": [""],
    "projects": [{"name": "", "description": "", "tech": [""]}]
  },
  "skill_check": {
    "skills": [{"skill": "Rust", "evidence_found": false, "depth": "shallow|ok|strong", "note": ""}],
    "flagged": ["...subset of skills with no evidence or depth=shallow..."],
    "checked_by": "llm | heuristic",
    "parsed_by": "llm | heuristic"
  },
  "baseline_score": null,
  "baseline_feedback": {},
  "updated_at": "..."
}
```
`heuristic` means no live LLM key was configured (or its output was invalid), so rule-based parsing was used.

### `GET /profile/{user_id}`
Own profile only; 404 until a resume or LinkedIn import exists.

### `POST /profile/baseline`
Request: `{"text": "<transcript, >= 15 words>", "duration_sec": 20}` (`duration_sec` optional; enables pace scoring).
Response: the profile, with `baseline_score` (0-100) and `baseline_feedback`
`{overall, fluency, vocabulary, filler_score, filler_rate_per_100_words, words_per_minute, word_count, filler_count, scored_on, tips[]}`.

---

## Planned Endpoints (Phases 2–7)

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
