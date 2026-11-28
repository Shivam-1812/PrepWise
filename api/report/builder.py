"""Builds the final report for a session, persists scores + memory tags."""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from analysis.scoring import aggregate_session, weakness_tags
from providers import ProviderRegistry
from report.ats import ats_card

FAILURE_THRESHOLD = 5.0  # turns scoring below this appear in Failure Replay
REJECTION_IRS_THRESHOLD = 60.0

RESOURCES = json.loads((Path(__file__).resolve().parent / "resources.json").read_text(encoding="utf-8"))


def build_roadmap(weak_topics: List[str], tags: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    for topic in weak_topics:
        res = RESOURCES["topics"].get(topic.lower())
        items.append({"area": topic, "kind": "topic", "resources": res or [],
                      "note": "" if res else "No curated resource yet; search for this topic and practise out loud."})
    for t in tags:
        res = RESOURCES["tags"].get(t["tag"])
        if res:
            items.append({"area": t["tag"].split(":", 1)[1].replace("-", " "), "kind": t["category"], "resources": res, "note": ""})
    return items


def failure_replay(turns: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    replay, elapsed = [], 0.0
    for t in turns:
        ev = t["evaluation"]
        if (t["score"] or 0) < FAILURE_THRESHOLD:
            missing = ev.get("missing") or []
            better = ev.get("better_answer") or (
                "Cover these points: " + ", ".join(missing) if missing else "Answer the question directly with a specific example.")
            replay.append({
                "turn_index": t["turn_index"], "t_offset_sec": round(elapsed), "round": t["round_type"],
                "question": t["question"], "answer": t["answer"], "score": t["score"],
                "what_was_missing": missing, "feedback": ev.get("feedback", ""), "better_answer": better,
            })
        elapsed += t["duration_sec"] or 0.0
    return replay


def rejection_note(irs: float, company: str, role: str, agg: Dict[str, Any]) -> Dict[str, Any]:
    reasons = []
    if agg["weak_topics"]:
        reasons.append("Technical depth was below the bar on: " + ", ".join(agg["weak_topics"]) + ".")
    if agg["avg_fillers_per_100_words"] > 5:
        reasons.append("Frequent filler words reduced the clarity of answers.")
    eye = agg["avg_eye_contact_pct"]
    if eye is not None and eye < 50:
        reasons.append("Limited eye contact came across as low confidence.")
    if not reasons:
        reasons.append("Overall answers lacked the depth and structure expected for this role.")
    triggered = irs < REJECTION_IRS_THRESHOLD
    message = (f"Thank you for interviewing for the {role} role at {company}. After careful consideration we have decided "
               "not to move forward at this time. " + " ".join(reasons)) if triggered else ""
    return {"triggered": triggered, "threshold": REJECTION_IRS_THRESHOLD, "message": message, "reasons": reasons}


async def build_and_store(providers: ProviderRegistry, session: Dict[str, Any]) -> Dict[str, Any]:
    store = providers.store
    turns = store.list_turns(session["id"])
    agg = aggregate_session(turns)
    profile = store.get_profile(session["user_id"])
    flagged = [f["skill"] for f in (profile or {}).get("skill_check", {}).get("flagged", [])]
    tags = weakness_tags(agg, turns, flagged)
    for tag in tags:
        store.upsert_weakness(session["user_id"], tag["tag"], tag["category"], tag["details"])

    scores = agg["scores"]
    state = session["state"]
    config = state["config"]
    metrics = agg["breakdown"]["turn_metrics"]
    strengths = [f"Strong on {t}" for t in agg["strong_topics"]]
    speech_turns_all = [t["evaluation"].get("speech") for t in turns if t["evaluation"].get("speech")]
    has_timing = any(sp.get("wpm") for sp in speech_turns_all)
    if agg["avg_eye_contact_pct"] is not None and agg["avg_eye_contact_pct"] >= 70:
        strengths.append(f"Good eye contact ({agg['avg_eye_contact_pct']}%)")
    if agg["avg_fillers_per_100_words"] <= 3 and has_timing:
        strengths.append("Clean delivery with few filler words")
    if scores["communication"] >= 75 and has_timing:
        strengths.append("Clear, well-paced communication")
    weak = [f"Weak on {t}" for t in agg["weak_topics"]]
    weak += [t["tag"].split(":", 1)[1].replace("-", " ").capitalize() for t in tags if t["category"] in ("communication", "behavioral", "confidence")]

    speech_turns = [t["evaluation"].get("speech") for t in turns if t["evaluation"].get("speech")]
    wpms = [s["wpm"] for s in speech_turns if s.get("wpm")]
    per_question = []
    for t in turns:
        sp = t["evaluation"].get("speech") or {}
        per_question.append({
            "turn_index": t["turn_index"], "round": t["round_type"], "difficulty": t["difficulty"],
            "topic": t["evaluation"].get("topic", ""), "question": t["question"], "answer": t["answer"][:300],
            "score": t["score"], "correct": t["evaluation"].get("correct"), "wpm": sp.get("wpm"),
            "fillers_per_100_words": sp.get("fillers_per_100_words"),
            "eye_contact_pct": (t.get("telemetry") or {}).get("eye_contact_pct"),
        })
    events = {}
    for e in state.get("events", []):
        events[e["type"]] = events.get(e["type"], 0) + 1

    report = {
        "session_id": session["id"], "company": session["company"], "role": session["role"], "persona": session["persona"],
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "irs": scores["irs"], "scores": scores, "radar": agg["radar"], "strengths": strengths, "weak_areas": weak,
        "per_question": per_question,
        "difficulty_path": [config["starting_difficulty"]] + [t["evaluation"]["transition"]["new"] for t in turns],
        "failure_replay": failure_replay(turns),
        "roadmap": build_roadmap(agg["weak_topics"], tags),
        "memory_tags": [t["tag"] for t in tags],
        "avg_eye_contact_pct": agg["avg_eye_contact_pct"],
        "speech_summary": {"avg_wpm": round(sum(wpms) / len(wpms), 1) if wpms else None,
                           "avg_fillers_per_100_words": agg["avg_fillers_per_100_words"],
                           "total_pauses": sum(s.get("pause_count", 0) for s in speech_turns)},
        "integrity": {"events": events, "note": "Paste and tab-switch events only; no video is stored."},
        "ats": await ats_card(providers.llm, profile, session["role"]),
        "rejection": rejection_note(scores["irs"], session["company"], session["role"], agg),
        "persona_is_simulation": session["persona"] == "biased",
        "notes": ([] if has_timing else [
            "Answers were typed, so pace, pauses and confidence could not be measured. Confidence is a neutral estimate; "
            "answer by voice for a real reading."]),
    }
    store.save_scores(session["id"], technical=scores["technical"], communication=scores["communication"],
                      confidence=scores["confidence"], behavioral=scores["behavioral"], irs=scores["irs"],
                      breakdown=agg["breakdown"], report=report)
    return report


async def end_session(providers: ProviderRegistry, session: Dict[str, Any]) -> Dict[str, Any]:
    """Idempotent: a session already ended with stored scores returns its existing report."""
    existing = providers.store.get_scores(session["id"])
    if session["status"] == "ended" and existing:
        return existing["report"]
    report = await build_and_store(providers, session)
    providers.store.update_session(session["id"], status="ended")
    return report
