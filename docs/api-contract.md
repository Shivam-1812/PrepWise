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

## Phases 2-7 Implemented Endpoints

All except `/planner/options` need `Authorization: Bearer <token>`. Errors are `{"detail": "..."}`
(401 auth, 403 other user's data, 404 not found / no report yet, 409 wrong state, 413 too large, 422 validation).

### Planner
- `GET /planner/options` -> `{companies:[{id,label,culture}], roles, rounds, personas:[{id,label,blurb}], bias_traits}`
- `POST /planner/generate` `{company, role, rounds[], persona, interview_date?, bias_trait?}` -> plan:
  `{id, company, role, rounds, persona, culture, plan:{summary, num_days, generated_by:"llm|template", days:[{day,focus,tasks[]}]},
  session_config:{rounds, persona, culture, question_budget, starting_difficulty, ...}}`
  Plan length = days until `interview_date` clamped to 1-14 (7 if no date).
- `GET /planner/{user_id}` -> latest plan (404 if none).

### Interview
- `POST /interview/start` `{plan_id?}` -> session view `{session_id, status, difficulty, schedule[], question_budget, turn_index,
  current_question, memory_applied[], weaknesses[], transcript[], event_counts, config}` (409 if no plan).
  `current_question = {id, text, topic, round, difficulty, kind:"spoken|coding", problem|null, source:"resume|bank|llm"}`;
  for `coding`, `problem = {id,title,statement,input_format,output_format,examples[2],hidden_test_count,starter_code:{python,javascript,java,cpp}}`.
- `POST /interview/turn` `{session_id, transcript, duration_sec, eye_contact_pct?, pause_count?, words?[{w,start,end}], interrupted?}` ->
  `{turn_index, evaluation:{score,correct:"true|partial|false",feedback,topic}, speech:{wpm,filler_count,fillers_per_100_words,pause_count,...},
  confident, transition:{previous,new,behaviour,topic_switch}, difficulty, done, next_question|null, memory_applied[]}`.
  `duration_sec = 0` means a typed answer (no pace/confidence data). On a coding question the turn is the spoken explanation;
  the code score comes from the last `/interview/code/run` for that question (70% tests, 30% explanation).
  Client "pause" = gap >= 1 s between recognition events; the server uses the 2 s rule only when `words` timestamps are supplied.
- `POST /interview/code/run` `{session_id, language: python|javascript|java|cpp, source_code}` ->
  `{passed,total,pass_ratio,results[{passed,hidden,stdout,expected,stderr,error,runtime_ms}],review,followup_question,runner}`.
  Only the first 2 tests reveal input/expected; the rest are hidden.
- `POST /interview/event` `{session_id, type: paste|tab_switch}` -> `{counts}`
- `GET /interview/session/{id}` -> session view (use to resume after refresh). `GET /interview/sessions` -> list with `irs` when ended.
- `POST /interview/end` `{session_id}` -> report (idempotent; also writes memory tags). 409 if no turns.

### Report, memory, demo
- `GET /report/{session_id}` -> `{irs, scores:{technical,communication,confidence,behavioral}, radar{technical,communication,confidence,problem_solving,domain_knowledge},
  strengths[], weak_areas[], per_question[], difficulty_path[], failure_replay[], roadmap[], memory_tags[], ats, rejection, integrity, notes[], ...}`
  `IRS = 0.40*technical + 0.30*communication + 0.20*confidence + 0.10*behavioral`. Inputs are stored in `scores.breakdown_json`.
- `GET /report/{session_id}/pdf` -> `application/pdf`
- `POST /report/{session_id}/debrief` `{reply?}` -> `{rejection:{triggered,message,reasons}, review|null}`
- `GET /memory/{user_id}` -> `{weaknesses:[{tag,category,count,last_seen_at,details}]}`
- `POST /demo/seed` (development only) -> `{session_id, created}`; loads a sample candidate with a finished session (idempotent).
