"""Pipeline B: communication metrics computed from the transcript + timestamps (no audio library)."""

import re
from typing import Any, Dict, List, Optional

from profile.baseline import filler_stats

PAUSE_THRESHOLD_SEC = 2.0
TARGET_WPM = 145
CONNECTORS = [
    "first", "second", "then", "because", "therefore", "however", "finally", "for example", "for instance",
    "as a result", "so that", "in addition", "on the other hand", "trade-off", "which means", "overall",
]
STAR_CUES = {
    "situation": ["when", "during", "at my", "in my", "last", "while", "project", "team", "internship", "college"],
    "task": ["responsible", "needed to", "had to", "goal", "task", "asked to", "my job", "objective"],
    "action": ["i built", "i led", "i decided", "i implemented", "i created", "i wrote", "i organised",
               "i organized", "i talked", "i set", "i designed", "i proposed", "i fixed", "i started", "i worked"],
    "result": ["result", "increased", "reduced", "improved", "saved", "%", "percent", "learned", "outcome",
               "achieved", "delivered", "launched"],
}


def pauses_from_words(words: List[Dict[str, Any]]) -> int:
    count = 0
    for prev, nxt in zip(words, words[1:]):
        try:
            if float(nxt["start"]) - float(prev["end"]) > PAUSE_THRESHOLD_SEC:
                count += 1
        except (KeyError, TypeError, ValueError):
            continue
    return count


def star_breakdown(text: str) -> Dict[str, bool]:
    lowered = text.lower()
    return {k: any(cue in lowered for cue in cues) for k, cues in STAR_CUES.items()}


def structure_score(text: str, n_words: int) -> float:
    lowered = text.lower()
    used = sum(1 for c in CONNECTORS if c in lowered)
    sentences = [s for s in re.split(r"[.!?]+", text) if s.strip()]
    avg_len = n_words / max(1, len(sentences))
    score = 35 + 13 * min(used, 4) + max(0.0, 13 - abs(avg_len - 16) * 1.5)
    if n_words < 20:
        score = min(score, 40)
    return round(min(score, 100.0), 1)


def analyze_speech(
    text: str,
    duration_sec: float,
    *,
    words: Optional[List[Dict[str, Any]]] = None,
    pause_count: Optional[int] = None,
    behavioral: bool = False,
) -> Dict[str, Any]:
    stats = filler_stats(text)
    n = stats["word_count"]
    minutes = duration_sec / 60 if duration_sec and duration_sec > 0 else None
    pauses = pauses_from_words(words) if words else int(pause_count or 0)

    wpm = n / minutes if minutes and n else None
    fillers_per_min = stats["filler_count"] / minutes if minutes else None
    fillers_per_100 = stats["filler_count"] / n * 100 if n else 0.0
    ttr = stats["unique_words"] / n if n else 0.0

    star = star_breakdown(text) if behavioral else None
    return {
        "word_count": n,
        "filler_count": stats["filler_count"],
        "fillers_per_100_words": round(fillers_per_100, 2),
        "fillers_per_min": round(fillers_per_min, 2) if fillers_per_min is not None else None,
        "wpm": round(wpm, 1) if wpm else None,
        "pause_count": pauses,
        "pauses_per_min": round(pauses / minutes, 2) if minutes else None,
        "vocab_variety": round(ttr, 3),
        "structure": structure_score(text, n),
        "star": star,
        "star_score": 25 * sum(star.values()) if star else None,
    }


def turn_communication_score(m: Dict[str, Any]) -> float:
    """0-100 communication score for one answer: pace 30%, fillers 30%, vocabulary 20%, structure 20%."""
    pace = max(0.0, 100 - abs(m["wpm"] - TARGET_WPM) * 0.8) if m.get("wpm") else 70.0
    filler = max(0.0, 100 - m["fillers_per_100_words"] * 10)
    vocab = min(100.0, m["vocab_variety"] * 100 * (1.25 if m["word_count"] > 80 else 1.0)) if m["word_count"] else 0.0
    return round(0.3 * pace + 0.3 * filler + 0.2 * vocab + 0.2 * m["structure"], 1)


def confidence_index(eye_contact_pct: Optional[float], m: Dict[str, Any]) -> float:
    """CI = 0.4*EyeContact + 0.3*(1-FillerRate_norm) + 0.3*(1-PauseRate_norm), on 0-100.

    Heuristic v1 (tune with real sessions). Norms: 10 fillers/min and 6 pauses/min both saturate at 1.
    If eye contact is unavailable (camera off / model failed) the remaining weights are renormalised.
    """
    filler_norm = min((m.get("fillers_per_min") or m["fillers_per_100_words"] * TARGET_WPM / 100) / 10, 1.0)
    pause_norm = min((m.get("pauses_per_min") or 0.0) / 6, 1.0)
    rest = 0.3 * (1 - filler_norm) + 0.3 * (1 - pause_norm)
    if eye_contact_pct is None:
        return round(100 * rest / 0.6, 1)
    eye = max(0.0, min(eye_contact_pct, 100.0)) / 100
    return round(100 * (0.4 * eye + rest), 1)
