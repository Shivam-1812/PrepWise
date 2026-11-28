"""Mock-rejection debrief: coaching on a professional reply to the recruiter."""

import re
from typing import Any, Dict, List


def review_reply(reply: str) -> Dict[str, Any]:
    text = reply.lower()
    n_words = len(reply.split())
    checks: List[Dict[str, Any]] = [
        {"item": "Thanks them for their time", "ok": bool(re.search(r"thank|appreciate|grateful", text))},
        {"item": "Stays polite and accepts the decision", "ok": not re.search(r"unfair|disagree|wrong|stupid|you missed|your loss", text)},
        {"item": "Asks for specific feedback", "ok": bool(re.search(r"feedback|improve|areas|learn", text))},
        {"item": "Keeps the door open for future roles", "ok": bool(re.search(r"future|opportunit|keep in touch|stay in touch|reapply", text))},
        {"item": "Concise (40-150 words)", "ok": 40 <= n_words <= 150},
    ]
    passed = sum(c["ok"] for c in checks)
    coach = ("Strong, professional reply." if passed == len(checks)
             else "Good start. Fix the unchecked items, then send. Tone matters most: stay grateful and forward-looking.")
    return {"checks": checks, "score": passed, "out_of": len(checks), "coach": coach, "word_count": n_words}
