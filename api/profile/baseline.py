"""Baseline communication scoring from a transcript (no audio or LLM needed)."""

import re
from typing import Any, Dict, List, Optional

FILLER_PHRASES = ["you know", "i mean", "sort of", "kind of"]
FILLER_WORDS = {"um", "uh", "umm", "uhh", "er", "erm", "like", "basically", "actually", "literally"}


def filler_stats(text: str) -> Dict[str, Any]:
    lowered = text.lower()
    words = re.findall(r"[a-z']+", lowered)
    count = sum(1 for w in words if w in FILLER_WORDS)
    for phrase in FILLER_PHRASES:
        count += lowered.count(phrase)
    return {"word_count": len(words), "filler_count": count, "unique_words": len(set(words))}


def score_baseline(text: str, duration_sec: Optional[float] = None) -> Dict[str, Any]:
    """Score fluency, vocabulary and filler rate (0-100 each) plus an overall score."""
    stats = filler_stats(text)
    n = stats["word_count"]
    if n < 15:
        raise ValueError("Answer too short to score - speak or type at least ~15 words.")

    filler_rate = stats["filler_count"] / n * 100  # fillers per 100 words
    filler_score = max(0.0, 100 - filler_rate * 10)

    ttr = stats["unique_words"] / n
    # Type-token ratio falls with length, so longer answers get a soft boost.
    vocab_score = min(100.0, ttr * 100 * (1.25 if n > 80 else 1.0))

    sentences = [s for s in re.split(r"[.!?]+", text) if s.strip()]
    avg_len = n / max(1, len(sentences))
    structure_score = max(0.0, 100 - abs(avg_len - 16) * 4)  # ~16 words/sentence reads well

    wpm: Optional[float] = None
    if duration_sec and duration_sec > 0:
        wpm = n / (duration_sec / 60)
        pace_score = max(0.0, 100 - abs(wpm - 145) * 0.8)  # ~145 wpm conversational target
        fluency = 0.6 * pace_score + 0.4 * structure_score
    else:
        fluency = structure_score

    overall = 0.4 * fluency + 0.3 * vocab_score + 0.3 * filler_score
    tips: List[str] = []
    if filler_rate > 3:
        tips.append(f"Filler words are frequent ({filler_rate:.1f} per 100 words); pause silently instead.")
    if wpm and wpm > 175:
        tips.append("You are speaking fast; slow down and finish thoughts.")
    if wpm and wpm < 110:
        tips.append("Pace is slow; aim for a steadier, more confident rhythm.")
    if ttr < 0.5 and n > 40:
        tips.append("Vocabulary repeats a lot; vary your phrasing.")
    if not tips:
        tips.append("Solid baseline. Keep answers structured and concise.")

    return {
        "overall": round(overall, 1),
        "fluency": round(fluency, 1),
        "vocabulary": round(vocab_score, 1),
        "filler_score": round(filler_score, 1),
        "filler_rate_per_100_words": round(filler_rate, 2),
        "words_per_minute": round(wpm, 1) if wpm else None,
        "word_count": n,
        "filler_count": stats["filler_count"],
        "scored_on": "audio-timed transcript" if wpm else "text only",
        "tips": tips,
    }
