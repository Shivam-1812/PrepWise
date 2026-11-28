"""Question selection, persona/culture styling, and heuristic answer evaluation (LLM fallback)."""

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

from analysis.speech import star_breakdown
from interview.difficulty import LEVELS

HERE = Path(__file__).resolve().parent


@lru_cache
def bank() -> List[Dict[str, Any]]:
    return json.loads((HERE / "question_bank.json").read_text(encoding="utf-8"))


@lru_cache
def problems() -> List[Dict[str, Any]]:
    return json.loads((HERE / "problems.json").read_text(encoding="utf-8"))


def bank_entry(question_id: Optional[str]) -> Optional[Dict[str, Any]]:
    return next((q for q in bank() if q["id"] == question_id), None)


def problem(problem_id: str) -> Optional[Dict[str, Any]]:
    return next((p for p in problems() if p["id"] == problem_id), None)


def _dist(a: str, b: str) -> int:
    return abs(LEVELS.index(a) - LEVELS.index(b))


def pick_bank_question(
    *,
    round_type: str,
    role: str,
    difficulty: str,
    asked_ids: List[str],
    prefer_topics: Optional[List[str]] = None,
    same_topic: Optional[str] = None,
    avoid_topic: Optional[str] = None,
) -> Dict[str, Any]:
    cands = [q for q in bank() if q["round"] == round_type and q["role"] in (role, "any")]
    fresh = [q for q in cands if q["id"] not in asked_ids] or [q for q in cands if q["id"] != (asked_ids[-1] if asked_ids else "")]
    prefer = {t.lower() for t in (prefer_topics or [])}

    def cost(item: tuple) -> tuple:
        idx, q = item
        c = 0 if round_type == "HR" else _dist(q["difficulty"], difficulty) * 10
        if same_topic and q["topic"] == same_topic:
            c -= 5
        if q["topic"].lower() in prefer:
            c -= 25
        if avoid_topic and q["topic"] == avoid_topic:
            c += 20
        return (c, idx)

    return min(enumerate(fresh), key=cost)[1]


def pick_problem(difficulty: str, asked_ids: List[str]) -> Dict[str, Any]:
    fresh = [p for p in problems() if p["id"] not in asked_ids] or problems()
    return min(fresh, key=lambda p: _dist(p["difficulty"], difficulty))


def public_problem(p: Dict[str, Any]) -> Dict[str, Any]:
    """Problem payload for the client: only the first two tests are visible; the rest stay hidden."""
    return {
        "id": p["id"], "title": p["title"], "topic": p["topic"], "difficulty": p["difficulty"],
        "statement": p["statement"], "input_format": p["input_format"], "output_format": p["output_format"],
        "examples": p["tests"][:2], "hidden_test_count": max(0, len(p["tests"]) - 2),
        "starter_code": starter_code(p),
    }


def starter_code(p: Dict[str, Any]) -> Dict[str, str]:
    note = f"Input: {p['input_format']}  Output: {p['output_format']}"
    return {
        "python": f"import sys\n\n# {note}\ndata = sys.stdin.read().split('\\n')\n\n# TODO: solve and print the answer\n",
        "javascript": f"const lines = require('fs').readFileSync(0, 'utf8').split('\\n');\n\n// {note}\n// TODO: solve and console.log the answer\n",
        "java": f"import java.util.*;\n\npublic class Main {{\n    // {note}\n    public static void main(String[] args) {{\n        Scanner sc = new Scanner(System.in);\n        // TODO: solve and print the answer\n    }}\n}}\n",
        "cpp": f"#include <bits/stdc++.h>\nusing namespace std;\n\n// {note}\nint main() {{\n    // TODO: read from cin, print the answer\n    return 0;\n}}\n",
    }


# ---------- styling ----------

PERSONA_LEAD = {
    "friendly": {"harder_followup": "Great, thanks for that. ", "rephrase_guide": "No worries, let's walk through it together. ",
                 "hint_simpler": "That's okay, here's a nudge. ", "topic_switch": "Nice work. Let's try something different. "},
    "strict": {"harder_followup": "Correct. Now be precise: ", "rephrase_guide": "That was incomplete. ",
               "hint_simpler": "That was wrong. ", "topic_switch": "Moving on. "},
    "interrupter": {"harder_followup": "Good, quickly: ", "rephrase_guide": "Too vague, tighten it. ",
                    "hint_simpler": "Not quite, keep it short. ", "topic_switch": "Okay, next topic. "},
    "biased": {"harder_followup": "Fine. Let's see if that was luck: ", "rephrase_guide": "Hmm, I expected more. ",
               "hint_simpler": "That's what I feared. ", "topic_switch": "Let's move on. "},
}


def style_question(
    persona: str, text: str, behaviour: Optional[str], hint: str = "", interrupted: bool = False
) -> str:
    lead = ""
    if interrupted:
        lead = {"interrupter": "Let me stop you there. ", "strict": "I'll cut you off, you're past time. "}.get(persona, "Let me jump in. ")
    elif behaviour:
        lead = PERSONA_LEAD.get(persona, PERSONA_LEAD["friendly"]).get(behaviour, "")
    if behaviour == "hint_simpler" and hint:
        lead += f"Hint: {hint} "
    elif behaviour == "rephrase_guide" and hint:
        lead += f"Think about this: {hint} "
    return (lead + text).strip()


def opener_question(persona: str, culture: Dict[str, Any], project: Dict[str, Any]) -> str:
    name = project["name"]
    base = {
        "friendly": f"Thanks for joining today! I noticed you built {name}. Could you tell me about it and what your role was?",
        "strict": f"Let's start. You list {name} on your resume. What exactly did you build, and which parts were yours?",
        "interrupter": f"Let's be quick. {name}: what is it, what was your part, and what was the hardest decision? Keep it short.",
        "biased": f"Alright. {name} is on your resume, but plenty of candidates pad theirs. What did you personally build?",
    }.get(persona, f"Tell me about {name}.")
    return f"{base} {culture['answer_suffix']}"


def pick_opening_project(profile: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    projects = (profile or {}).get("parsed", {}).get("projects", [])
    projects = [p for p in projects if p.get("name")]
    if not projects:
        return None
    return max(projects, key=lambda p: (len(p.get("tech", [])), len(p.get("description", ""))))


def build_schedule(rounds: List[str], budget: int) -> List[str]:
    """Technical turns first, one Coding turn, then HR turns."""
    if rounds == ["Coding"]:
        return ["Coding", "Coding"]
    coding = 1 if "Coding" in rounds else 0
    rest = max(budget - coding, 1)
    hr = tech = 0
    if "HR" in rounds and "Technical" in rounds:
        hr = max(1, round(rest * 0.3))
        tech = rest - hr
    elif "HR" in rounds:
        hr = rest
    else:
        tech = rest
    return ["Technical"] * tech + ["Coding"] * coding + ["HR"] * hr


# ---------- heuristic evaluation ----------

CONTENT_STOP = set("the a an and or of to in is are for with on it that this how what why would you your do does can be as at by from".split())
REASONING_MARKERS = ["because", "therefore", "trade-off", "tradeoff", "complexity", "o(", "for example", "edge case", "however"]


def _persona_adjust(score: float, persona: str) -> float:
    return score + {"friendly": 0.5, "strict": -0.5, "biased": -1.0}.get(persona, 0.0)


def heuristic_eval(entry: Optional[Dict[str, Any]], question: str, answer: str, persona: str, round_type: str) -> Dict[str, Any]:
    text = answer.lower()
    words = re.findall(r"[a-z0-9']+", text)
    n = len(words)
    if entry:
        keywords = entry["keywords"]
    else:
        keywords = sorted({w for w in re.findall(r"[a-z]{4,}", question.lower()) if w not in CONTENT_STOP})[:6]
    matched = [k for k in keywords if k in text]
    ratio = len(matched) / len(keywords) if keywords else 0.0

    if entry is None and round_type != "HR":
        # Open-ended resume/probe question: no keyword key, so score depth and specificity instead.
        own_work = any(c in text for c in ("i built", "i implemented", "i designed", "i wrote", "i used", "i led", "i created"))
        base = (4.0 * min(n / 70, 1.0) + 2.0 * own_work + 1.5 * bool(re.search(r"\d", text))
                + 2.0 * any(m in text for m in REASONING_MARKERS))
        missing = [x for x, ok in (("what you personally built", own_work), ("a concrete number or result", bool(re.search(r"\d", text)))) if not ok]
    elif round_type == "HR":
        star = star_breakdown(answer)
        base = 2.0 * sum(star.values()) + 1.0 * min(n / 60, 1.0) + (0.5 if any(m in text for m in REASONING_MARKERS) else 0)
        missing = [f"the {k.capitalize()} of your story" for k, v in star.items() if not v]
    else:
        base = 7.5 * ratio + 2.0 * min(n / 60, 1.0) + (0.5 if any(m in text for m in REASONING_MARKERS) else 0)
        missing = [k for k in keywords if k not in matched]
    if n < 8:
        base = min(base, 2.0)
    score = round(max(0.0, min(10.0, _persona_adjust(base, persona))), 1)
    correct = "true" if score >= 7 else "partial" if score >= 4 else "false"

    if correct == "true":
        feedback = "Solid answer" + (", could add a bit more depth." if missing else ".")
    elif correct == "partial":
        feedback = "Partly there, but it missed: " + ", ".join(missing[:3]) + "." if missing else "Partly there, add more detail."
    else:
        feedback = "This did not address the core of the question." + (f" Key ideas to cover: {', '.join(missing[:3])}." if missing else "")
    return {
        "score": score,
        "correct": correct,
        "feedback": feedback,
        "missing": missing[:5],
        "better_answer": entry["model_answer"] if entry else "",
        "topic": entry["topic"] if entry else "resume project",
        "hint": entry["hint"] if entry else "",
    }
