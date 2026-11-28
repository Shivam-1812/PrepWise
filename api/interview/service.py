"""Interview session lifecycle: start, per-turn evaluation, code runs, events, end."""

import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from analysis.speech import analyze_speech
from interview import questions as Q
from interview.difficulty import DifficultyEngine, is_confident
from llm_util import llm_json
from planner import catalog
from providers import ProviderRegistry

PROMPTS = Path(__file__).resolve().parent.parent / "prompts"
CODE_SCORE_WEIGHT = 0.7  # tests passed vs. quality of the spoken explanation


def _read(name: str) -> str:
    return (PROMPTS / name).read_text(encoding="utf-8")


def _score_to_correct(score: float) -> str:
    return "true" if score >= 7 else "partial" if score >= 4 else "false"


def candidate_context(profile: Optional[Dict[str, Any]], weaknesses: List[Dict[str, Any]]) -> str:
    lines = []
    if profile:
        p = profile["parsed"]
        lines.append(f"Name: {p.get('name') or 'Candidate'}. {p.get('summary', '')}".strip())
        lines.append("Skills: " + ", ".join(p.get("skills", [])[:15]))
        flagged = [f["skill"] for f in profile["skill_check"].get("flagged", [])]
        if flagged:
            lines.append("Claimed but weakly evidenced skills (probe these): " + ", ".join(flagged))
        for pr in p.get("projects", [])[:3]:
            lines.append(f"Project {pr['name']}: {pr.get('description', '')[:160]}")
    else:
        lines.append("No resume on file; ask general questions.")
    if weaknesses:
        lines.append("Recurring weaknesses from past sessions (ask about these): " + ", ".join(w["tag"] for w in weaknesses))
    return "\n".join(lines)


def build_system_prompt(config: Dict[str, Any], profile: Optional[Dict[str, Any]], weaknesses: List[Dict[str, Any]]) -> str:
    culture = catalog.culture(config["culture"])
    company = catalog.company(config["company_id"])
    return _read("interview_system.txt").format(
        role=config["role"],
        company=config["company_label"],
        persona=catalog.persona_prompt(config["persona"], config.get("bias_trait", "")),
        culture_label=culture["label"],
        culture_tone=culture["tone"],
        culture_focus=", ".join(culture["focus_areas"]),
        knowledge=company["knowledge"],
        candidate=candidate_context(profile, weaknesses),
    )


def _validate_eval(data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    score = float(data["score"])
    nq = data.get("next_questions")
    if not isinstance(nq, dict):
        return None
    questions = {k: str(nq[k]).strip() for k in ("easier", "same", "harder", "new_topic") if nq.get(k)}
    if len(questions) < 4:
        return None
    score = max(0.0, min(10.0, score))
    return {
        "score": round(score, 1),
        "correct": _score_to_correct(score),
        "feedback": str(data.get("feedback", "")),
        "missing": [str(m) for m in data.get("missing", [])][:5] if isinstance(data.get("missing"), list) else [],
        "better_answer": str(data.get("better_answer", "")),
        "topic": str(data.get("topic", "general")),
        "next_questions": questions,
    }


async def llm_evaluate(
    providers: ProviderRegistry, state: Dict[str, Any], session: Dict[str, Any], turns: List[Dict[str, Any]],
    answer: str, next_round: Optional[str],
) -> Optional[Dict[str, Any]]:
    config = state["config"]
    profile = providers.store.get_profile(session["user_id"])
    system = build_system_prompt(config, profile, state.get("weaknesses", []))
    history = [{"question": t["question"], "answer": t["answer"][:400], "score": t["score"]} for t in turns[-5:]]
    cq = state["current_question"]
    user = (
        f"{_read('rubric.txt')}\n\n"
        + json.dumps({
            "recent_history": history,
            "question_asked": cq["text"],
            "round": cq["round"],
            "difficulty": cq["difficulty"],
            "candidate_answer": answer,
            "next_round": next_round,
            "sample_questions_for_style": catalog.culture(config["culture"])["sample_questions"][:5],
        })
        + "\n\nReturn ONLY JSON: {\"score\": number, \"correct\": \"true|partial|false\", \"feedback\": string (1-2 sentences), "
          "\"missing\": [string], \"better_answer\": string (2-3 sentences), \"topic\": string, "
          "\"next_questions\": {\"easier\": string, \"same\": string, \"harder\": string, \"new_topic\": string}} "
          "where each next question is a spoken question for the next round at that difficulty/behaviour."
    )
    return await llm_json(providers.llm, user, system, _validate_eval, temperature=0.1)


# ---------------- session start ----------------

def _first_question(providers, config, profile, weak_topics, schedule) -> Dict[str, Any]:
    culture = catalog.culture(config["culture"])
    difficulty = config["starting_difficulty"]
    round_type = schedule[0]
    if round_type == "Coding":
        p = Q.pick_problem(difficulty, [])
        return _coding_question(p, difficulty)
    project = Q.pick_opening_project(profile)
    if project and round_type == "Technical":
        return {"id": None, "text": Q.opener_question(config["persona"], culture, project), "topic": "resume project",
                "round": round_type, "difficulty": difficulty, "kind": "spoken", "problem": None, "source": "resume"}
    entry = Q.pick_bank_question(round_type=round_type, role=config["role"], difficulty=difficulty, asked_ids=[],
                                 prefer_topics=weak_topics)
    return _bank_question(entry, config["persona"], None, difficulty, round_type)


def _weakness_topics(weaknesses: List[Dict[str, Any]]) -> List[str]:
    return [w["details"].get("topic", "") for w in weaknesses if w["tag"].startswith("topic:")]


def _bank_question(entry, persona, behaviour, difficulty, round_type, hint="", interrupted=False) -> Dict[str, Any]:
    return {"id": entry["id"], "text": Q.style_question(persona, entry["text"], behaviour, hint, interrupted),
            "topic": entry["topic"], "round": round_type, "difficulty": entry["difficulty"] if round_type != "HR" else difficulty,
            "kind": "spoken", "problem": None, "source": "bank"}


def _coding_question(p: Dict[str, Any], difficulty: str, lead: str = "") -> Dict[str, Any]:
    text = f"{lead}Here's a coding problem: {p['title']}. {p['statement']} Write and run your solution, then explain your approach."
    return {"id": p["id"], "text": text.strip(), "topic": p["topic"], "round": "Coding", "difficulty": p["difficulty"],
            "kind": "coding", "problem": Q.public_problem(p), "source": "bank"}


async def start_session(providers: ProviderRegistry, user: Dict[str, Any], plan_id: Optional[str]) -> Dict[str, Any]:
    store = providers.store
    plan = store.get_plan(plan_id) if plan_id else store.get_latest_plan(user["id"])
    if not plan or plan["user_id"] != user["id"]:
        raise HTTPException(status_code=409, detail="Generate a prep plan first (Planner page).")
    config = plan["session_config"]
    profile = store.get_profile(user["id"])
    all_weaknesses = store.list_weaknesses(user["id"])
    weaknesses = all_weaknesses[:3]  # shown to the interviewer prompt and the UI
    weak_topics = _weakness_topics(all_weaknesses)[:3]  # used to steer question selection
    schedule = Q.build_schedule(config["rounds"], config["question_budget"])
    engine = DifficultyEngine(level=config["starting_difficulty"])
    first = _first_question(providers, config, profile, weak_topics, schedule)
    state = {
        "config": config, "schedule": schedule, "engine": engine.to_state(),
        "asked_ids": [first["id"]] if first["id"] else [], "asked_topics": [first["topic"]],
        "current_question": first, "weaknesses": weaknesses, "weak_topics": weak_topics, "memory_applied": [], "events": [], "pending_code": None,
    }
    session = store.create_session(user["id"], plan_id=plan["id"], company=config["company_label"], role=config["role"],
                                   persona=config["persona"], difficulty=config["starting_difficulty"], state=state)
    return session_view(providers, session)


def session_view(providers: ProviderRegistry, session: Dict[str, Any]) -> Dict[str, Any]:
    state = session["state"]
    turns = providers.store.list_turns(session["id"])
    return {
        "session_id": session["id"], "status": session["status"], "company": session["company"], "role": session["role"],
        "persona": session["persona"], "difficulty": session["difficulty"], "config": state["config"],
        "schedule": state["schedule"], "question_budget": len(state["schedule"]), "turn_index": len(turns),
        "current_question": state["current_question"], "memory_applied": state["memory_applied"],
        "weaknesses": [w["tag"] for w in state.get("weaknesses", [])],
        "transcript": [{"turn_index": t["turn_index"], "round": t["round_type"], "question": t["question"],
                        "answer": t["answer"], "score": t["score"], "difficulty": t["difficulty"],
                        "correct": t["evaluation"].get("correct"), "feedback": t["evaluation"].get("feedback")} for t in turns],
        "event_counts": _event_counts(state),
    }


def _event_counts(state: Dict[str, Any]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for e in state.get("events", []):
        counts[e["type"]] = counts.get(e["type"], 0) + 1
    return counts


def load_active(providers: ProviderRegistry, user: Dict[str, Any], session_id: str) -> Dict[str, Any]:
    session = providers.store.get_session(session_id)
    if not session or session["user_id"] != user["id"]:
        raise HTTPException(status_code=404, detail="Session not found.")
    return session


# ---------------- turn ----------------

def _explanation_score(text: str) -> float:
    n = len(text.split())
    markers = sum(1 for m in ("because", "complexity", "o(", "loop", "hash", "trade", "space", "time") if m in text.lower())
    return round(min(10.0, n / 6 + markers), 1)


async def handle_turn(providers: ProviderRegistry, user: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
    store = providers.store
    session = load_active(providers, user, payload["session_id"])
    if session["status"] != "active":
        raise HTTPException(status_code=409, detail="This session has ended.")
    state = session["state"]
    cq = state["current_question"]
    if not cq:
        raise HTTPException(status_code=409, detail="No open question; end the session.")
    turns = store.list_turns(session["id"])
    turn_index = len(turns)
    config = state["config"]
    persona = config["persona"]
    answer = (payload.get("transcript") or "").strip()
    duration = float(payload.get("duration_sec") or 0)
    round_type = cq["round"]

    speech = analyze_speech(answer, duration, words=payload.get("words"), pause_count=payload.get("pause_count"),
                            behavioral=round_type == "HR")
    eye = payload.get("eye_contact_pct")
    next_round = state["schedule"][turn_index + 1] if turn_index + 1 < len(state["schedule"]) else None

    # ---- evaluate ----
    code_info = None
    llm_eval = None
    if round_type == "Coding":
        pending = state.get("pending_code") or {}
        ratio = pending.get("pass_ratio", 0.0)
        explain = _explanation_score(answer)
        score = round(CODE_SCORE_WEIGHT * ratio * 10 + (1 - CODE_SCORE_WEIGHT) * explain, 1)
        code_info = {"language": pending.get("language"), "passed": pending.get("passed", 0),
                     "total": pending.get("total", 0), "pass_ratio": ratio, "runs": pending.get("runs", 0),
                     "review": pending.get("review")}
        prob = Q.problem(cq["id"])
        evaluation = {
            "score": score, "correct": _score_to_correct(score), "topic": cq["topic"],
            "feedback": (f"{code_info['passed']}/{code_info['total']} tests passed. "
                         + ("Good explanation." if explain >= 6 else "Explain your approach and complexity more clearly.")
                         if pending else "No code was run before answering."),
            "missing": [] if ratio >= 1 else ["a solution that passes all tests"],
            "better_answer": f"Aim to pass every test case for '{prob['title']}' and justify your approach and its time/space complexity." if prob else "",
            "hint": "",
        }
    else:
        entry = Q.bank_entry(cq.get("id"))
        if answer:
            llm_eval = await llm_evaluate(providers, state, session, turns, answer, next_round)
        if llm_eval:
            evaluation = {**llm_eval, "hint": entry["hint"] if entry else ""}
        else:
            evaluation = Q.heuristic_eval(entry, cq["text"], answer, persona, round_type)
            if not answer:
                evaluation.update(score=0.0, correct="false", feedback="No answer was given.")
    evaluation["speech"] = speech
    evaluation["round"] = round_type
    evaluation["question_id"] = cq.get("id")

    # ---- difficulty transition ----
    engine = DifficultyEngine.from_state(state["engine"])
    confident = is_confident(eye, speech["fillers_per_100_words"] if speech["word_count"] else None)
    transition = engine.step(evaluation["correct"], confident)
    evaluation["transition"] = transition.as_dict()
    evaluation["confident"] = confident

    telemetry = {"eye_contact_pct": eye, "pause_count": speech["pause_count"], "interrupted": bool(payload.get("interrupted")),
                 "code": code_info}
    stored_eval = {k: v for k, v in evaluation.items() if k != "next_questions"}
    turn = store.add_turn(session["id"], turn_index=turn_index, round_type=round_type, difficulty=cq["difficulty"],
                          question=cq["text"], answer=answer, duration_sec=duration, telemetry=telemetry,
                          evaluation=stored_eval, score=evaluation["score"])

    # ---- next question ----
    done = next_round is None
    next_q: Optional[Dict[str, Any]] = None
    if not done:
        next_q = _next_question(providers, state, config, next_round, transition, evaluation, llm_eval,
                                turn_index, bool(payload.get("interrupted")))
        state["asked_ids"] = state["asked_ids"] + ([next_q["id"]] if next_q["id"] else [])
        state["asked_topics"] = state["asked_topics"] + [next_q["topic"]]
    state.update(engine=engine.to_state(), current_question=next_q, pending_code=None)
    store.update_session(session["id"], state=state, difficulty=engine.level)

    return {
        "turn_index": turn_index,
        "evaluation": {"score": evaluation["score"], "correct": evaluation["correct"], "feedback": evaluation["feedback"],
                       "topic": evaluation.get("topic", "")},
        "speech": speech, "confident": confident, "transition": transition.as_dict(),
        "difficulty": engine.level, "done": done, "next_question": next_q, "turn_id": turn["id"],
        "memory_applied": state["memory_applied"],
    }


def _next_question(providers, state, config, next_round, transition, evaluation, llm_eval, turn_index, interrupted):
    persona = config["persona"]
    level = transition.new
    if next_round == "Coding":
        p = Q.pick_problem(level, state["asked_ids"])
        return _coding_question(p, level, Q.PERSONA_LEAD.get(persona, {}).get(transition.behaviour, ""))

    if llm_eval:  # live LLM wrote four candidates: pick by transition behaviour
        key = {"harder_followup": "harder", "rephrase_guide": "same", "hint_simpler": "easier", "topic_switch": "new_topic"}[transition.behaviour]
        text = llm_eval["next_questions"][key]
        text = Q.style_question(persona, text, None, interrupted=interrupted)
        return {"id": None, "text": text, "topic": evaluation.get("topic", "general") if key != "new_topic" else "new topic",
                "round": next_round, "difficulty": level, "kind": "spoken", "problem": None, "source": "llm"}

    weak_topics = state.get("weak_topics", [])
    prefer = None
    # Interview Memory: the question right after the opener targets a recorded weakness.
    if turn_index == 0 and next_round == "Technical" and weak_topics:
        prefer = weak_topics
    last_topic = evaluation.get("topic")
    entry = Q.pick_bank_question(
        round_type=next_round, role=config["role"], difficulty=level, asked_ids=state["asked_ids"],
        prefer_topics=prefer,
        same_topic=last_topic if transition.behaviour in ("harder_followup", "rephrase_guide", "hint_simpler") else None,
        avoid_topic=last_topic if transition.topic_switch else None,
    )
    if prefer and entry["topic"].lower() in {t.lower() for t in prefer}:
        state["memory_applied"] = sorted(set(state["memory_applied"]) | {f"topic:{entry['topic']}"})
    return _bank_question(entry, persona, transition.behaviour, level, next_round, hint=evaluation.get("hint", ""),
                          interrupted=interrupted)


# ---------------- code ----------------

def _static_review(code: str, ratio: float) -> Dict[str, Any]:
    lines = [l for l in code.splitlines() if l.strip()]
    loops = [len(l) - len(l.lstrip()) for l in lines if l.strip().startswith(("for ", "while ", "for(", "while("))]
    nested = any(b > a for a, b in zip(loops, loops[1:]))
    comp = "O(n^2) or worse (nested loops)" if nested else "likely O(n) or O(n log n)"
    return {
        "correctness": "All visible and hidden tests passed." if ratio >= 1 else f"Only {round(ratio * 100)}% of tests passed.",
        "time_complexity": comp, "space_complexity": "Not analysed (static review only).",
        "style": "Add comments or descriptive names where logic is not obvious." if len(lines) > 3 else "Very short solution.",
        "followup_question": "Why did you choose this approach, and what is its time complexity?",
        "score": round(ratio * 10, 1), "reviewed_by": "static",
    }


async def run_code(providers: ProviderRegistry, user: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
    session = load_active(providers, user, payload["session_id"])
    state = session["state"]
    cq = state["current_question"]
    if session["status"] != "active" or not cq or cq["kind"] != "coding":
        raise HTTPException(status_code=409, detail="The current question is not a coding question.")
    language = payload["language"]
    if language not in ("python", "javascript", "java", "cpp"):
        raise HTTPException(status_code=422, detail="Language must be python, javascript, java or cpp.")
    code = payload["source_code"]
    if len(code) > 20_000:
        raise HTTPException(status_code=413, detail="Source code too large.")
    prob = Q.problem(cq["id"])
    started = time.perf_counter()
    result = await providers.code_runner.run_code(language, code, prob["tests"])
    ratio = result["passed_count"] / max(1, result["total_count"])

    review = None
    sys_prompt = _read("code_review.txt")
    review = await llm_json(
        providers.llm, json.dumps({"problem": prob["statement"], "language": language, "code": code,
                                   "tests_passed": f"{result['passed_count']}/{result['total_count']}"}),
        sys_prompt, lambda d: {**{k: str(d[k]) for k in ("correctness", "time_complexity", "space_complexity", "style", "followup_question")},
                               "score": float(d.get("score", ratio * 10)), "reviewed_by": "llm"})
    review = review or _static_review(code, ratio)

    prev = state.get("pending_code") or {}
    state["pending_code"] = {"language": language, "passed": result["passed_count"], "total": result["total_count"],
                             "pass_ratio": ratio, "review": review, "runs": prev.get("runs", 0) + 1}
    providers.store.update_session(session["id"], state=state)

    visible = [dict(r, hidden=i >= 2) for i, r in enumerate(result["results"])]
    for r in visible:
        if r["hidden"]:
            r.update(stdout="", expected="", stderr="")  # hide hidden-test details
        r.pop("case_index", None)
    return {"passed": result["passed_count"], "total": result["total_count"], "pass_ratio": ratio,
            "results": visible, "review": review, "followup_question": review["followup_question"],
            "runner": result["provider"], "elapsed_ms": int((time.perf_counter() - started) * 1000)}


# ---------------- events ----------------

def log_event(providers: ProviderRegistry, user: Dict[str, Any], session_id: str, event_type: str) -> Dict[str, int]:
    session = load_active(providers, user, session_id)
    state = session["state"]
    cq = state.get("current_question") or {}
    state.setdefault("events", []).append({"type": event_type, "round": cq.get("round"), "ts": time.time()})
    providers.store.update_session(session_id, state=state)
    return _event_counts(state)
