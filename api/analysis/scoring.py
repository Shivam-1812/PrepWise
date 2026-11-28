"""Session-level aggregation: technical / communication / confidence / behavioral and IRS.

IRS = 0.40*Technical + 0.30*Communication + 0.20*Confidence + 0.10*Behavioral (all 0-100).
Every number is derived from stored turn metrics and the inputs are returned in `breakdown`
so scores can be recalculated later.
"""

from collections import defaultdict
from typing import Any, Dict, List, Optional

from analysis.speech import confidence_index, turn_communication_score

IRS_WEIGHTS = {"technical": 0.40, "communication": 0.30, "confidence": 0.20, "behavioral": 0.10}
WEAK_SCORE_THRESHOLD = 5.0  # any turn below this marks its topic weak (same bar as Failure Replay)
NON_TOPICS = {"", "general", "resume project", "new topic", "behavioral"}


def _mean(values: List[float], default: float = 0.0) -> float:
    return sum(values) / len(values) if values else default


def compute_irs(technical: float, communication: float, confidence: float, behavioral: float) -> float:
    return round(
        IRS_WEIGHTS["technical"] * technical
        + IRS_WEIGHTS["communication"] * communication
        + IRS_WEIGHTS["confidence"] * confidence
        + IRS_WEIGHTS["behavioral"] * behavioral,
        1,
    )


def turn_metrics(turn: Dict[str, Any]) -> Dict[str, Any]:
    ev = turn["evaluation"]
    speech = ev.get("speech") or {}
    eye = (turn.get("telemetry") or {}).get("eye_contact_pct")
    out: Dict[str, Any] = {
        "turn_index": turn["turn_index"],
        "round": turn["round_type"],
        "topic": ev.get("topic", ""),
        "score": turn.get("score") or 0.0,
        "duration_sec": turn.get("duration_sec") or 0.0,
        "eye_contact_pct": eye,
    }
    if speech:
        out["communication"] = turn_communication_score(speech)
        out["timed"] = speech.get("wpm") is not None
        if out["timed"]:  # typed answers carry no timing, so they say nothing about confidence
            out["confidence_index"] = confidence_index(eye, speech)
        out["fillers_per_100_words"] = speech["fillers_per_100_words"]
        out["star_score"] = speech.get("star_score")
        out["structure"] = speech["structure"]
    return out


def aggregate_session(turns: List[Dict[str, Any]]) -> Dict[str, Any]:
    metrics = [turn_metrics(t) for t in turns]
    technical_turns = [m for m in metrics if m["round"] in ("Technical", "Coding")]
    hr_turns = [m for m in metrics if m["round"] == "HR"]
    with_speech = [m for m in metrics if "communication" in m]

    technical = _mean([m["score"] * 10 for m in technical_turns or metrics])
    communication = _mean([m["communication"] for m in with_speech])

    timed = [m for m in with_speech if "confidence_index" in m]
    weights = [max(m["duration_sec"], 1.0) for m in timed]
    confidence_estimated = not timed
    # No spoken (timed) answers: use a neutral 50 and flag it rather than invent a high score.
    confidence = sum(m["confidence_index"] * w for m, w in zip(timed, weights)) / sum(weights) if timed else 50.0

    star = [0.5 * m["star_score"] + 0.5 * m["score"] * 10 for m in hr_turns if m.get("star_score") is not None]
    behavioral = _mean(star) if star else _mean([m["structure"] for m in with_speech])

    scores = {
        "technical": round(technical, 1),
        "communication": round(communication, 1),
        "confidence": round(confidence, 1),
        "behavioral": round(behavioral, 1),
    }
    scores["irs"] = compute_irs(**scores)

    coding = [m for m in metrics if m["round"] == "Coding"]
    non_coding_tech = [m for m in metrics if m["round"] == "Technical"]
    radar = {
        "technical": scores["technical"],
        "communication": scores["communication"],
        "confidence": scores["confidence"],
        "problem_solving": round(_mean([m["score"] * 10 for m in coding], scores["technical"]), 1),
        "domain_knowledge": round(_mean([m["score"] * 10 for m in non_coding_tech], scores["technical"]), 1),
    }

    topic_scores: Dict[str, List[float]] = defaultdict(list)
    for m in technical_turns:
        if m["topic"] not in NON_TOPICS:
            topic_scores[m["topic"]].append(m["score"])
    weak_topics = sorted(t for t, v in topic_scores.items() if min(v) < WEAK_SCORE_THRESHOLD)
    strong_topics = sorted(t for t, v in topic_scores.items() if min(v) >= 7)

    eye_values = [m["eye_contact_pct"] for m in metrics if m["eye_contact_pct"] is not None]
    return {
        "scores": scores,
        "radar": radar,
        "weak_topics": weak_topics,
        "strong_topics": strong_topics,
        "confidence_estimated": confidence_estimated,
        "avg_eye_contact_pct": round(_mean(eye_values), 1) if eye_values else None,
        "avg_fillers_per_100_words": round(_mean([m["fillers_per_100_words"] for m in with_speech]), 2),
        "breakdown": {"weights": IRS_WEIGHTS, "turn_metrics": metrics},
    }


def weakness_tags(
    agg: Dict[str, Any], turns: List[Dict[str, Any]], flagged_skills: List[str]
) -> List[Dict[str, Any]]:
    """Interview Memory System: tags to remember for the next session."""
    tags: List[Dict[str, Any]] = []
    for topic in agg["weak_topics"]:
        tags.append({"tag": f"topic:{topic}", "category": "technical", "details": {"topic": topic}})
    if agg["avg_fillers_per_100_words"] > 5:
        tags.append({"tag": "communication:filler-words", "category": "communication",
                     "details": {"fillers_per_100_words": agg["avg_fillers_per_100_words"]}})
    hr = [m for m in agg["breakdown"]["turn_metrics"] if m["round"] == "HR" and m.get("star_score") is not None]
    if hr and _mean([m["star_score"] for m in hr]) < 60:
        tags.append({"tag": "behavioral:weak-star-structure", "category": "behavioral",
                     "details": {"avg_star_score": round(_mean([m["star_score"] for m in hr]), 1)}})
    eye = agg["avg_eye_contact_pct"]
    if eye is not None and eye < 50:
        tags.append({"tag": "confidence:low-eye-contact", "category": "confidence", "details": {"avg_eye_contact_pct": eye}})
    for skill in flagged_skills:
        tags.append({"tag": f"resume:{skill}", "category": "resume", "details": {"skill": skill}})
    return tags
