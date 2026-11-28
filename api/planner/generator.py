"""Prep plan generator (LLM with deterministic fallback) and session configuration."""

import json
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

from llm_util import llm_json
from planner import catalog
from providers.base import LLMClient

MAX_PLAN_DAYS = 14
PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"

ROLE_TOPICS: Dict[str, List[str]] = {
    "SDE-1": [
        "Arrays & hashing", "Strings & two pointers", "Sliding window", "Stacks & queues", "Trees & recursion",
        "Graphs (BFS/DFS)", "Dynamic programming basics", "OOP & design basics", "DBMS & SQL", "OS & networking basics",
        "System design basics", "Behavioural stories (STAR)",
    ],
    "Data Analyst": [
        "SQL joins & aggregations", "SQL window functions", "Statistics fundamentals", "Python/pandas drills",
        "Excel & dashboards", "A/B testing & metrics", "Case study: diagnosing a metric drop", "Data cleaning scenarios",
        "Storytelling with data", "Behavioural stories (STAR)",
    ],
}
LEVEL = ["Easy", "Medium", "Hard"]


def days_until(interview_date: Optional[str], today: Optional[date] = None) -> int:
    """Days available for preparation, clamped to [1, MAX_PLAN_DAYS]."""
    today = today or date.today()
    if not interview_date:
        return 7
    try:
        delta = (date.fromisoformat(interview_date) - today).days
    except ValueError:
        return 7
    return max(1, min(delta, MAX_PLAN_DAYS))


def starting_difficulty(culture_id: str, persona: str) -> str:
    idx = 0 if culture_id == "mnc_service" else 1
    if persona == "strict":
        idx += 1
    return LEVEL[min(idx, 2)]


def build_session_config(
    *, company_id: str, role: str, rounds: List[str], persona: str, bias_trait: str = "", question_budget: int = 7
) -> Dict[str, Any]:
    comp = catalog.company(company_id)
    return {
        "company_id": company_id,
        "company_label": comp["label"],
        "role": role,
        "rounds": rounds,
        "persona": persona,
        "bias_trait": bias_trait if persona == "biased" else "",
        "culture": comp["culture"],
        "question_budget": max(len(rounds), min(question_budget, 8)),
        "starting_difficulty": starting_difficulty(comp["culture"], persona),
    }


def fallback_plan(*, num_days: int, role: str, culture_id: str, flagged: List[str], weaknesses: List[str]) -> Dict[str, Any]:
    topics = ROLE_TOPICS.get(role, ROLE_TOPICS["SDE-1"])
    focus_items: List[str] = [f"Strengthen: {w}" for w in weaknesses]
    focus_items += [f"Prove your claim: {s}" for s in flagged]
    focus_items += topics
    culture = catalog.culture(culture_id)
    days: List[Dict[str, Any]] = []
    body_days = max(1, num_days - 1)
    for i in range(body_days):
        focus = focus_items[i % len(focus_items)]
        tasks = [
            f"Study the core ideas for: {focus.split(': ', 1)[-1]}",
            "Solve or answer 3 practice problems and explain each out loud",
            f"Rehearse one answer in the style this company expects ({culture['focus_areas'][i % len(culture['focus_areas'])]})",
        ]
        if focus.startswith("Prove your claim"):
            tasks.insert(1, "Build or review a small project that genuinely uses this skill so you can discuss it in depth")
        days.append({"day": i + 1, "focus": focus, "tasks": tasks})
    days.append({
        "day": num_days,
        "focus": "Full mock interview & rest",
        "tasks": ["Run a full PrepWise mock interview", "Review the Failure Replay and fix the top 2 gaps", "Sleep early"],
    })
    return {"summary": f"{num_days}-day plan for {role}, tuned to a {culture['label']} interview.", "days": days}


def _validate_plan(data: Dict[str, Any], num_days: int) -> Optional[Dict[str, Any]]:
    days = data.get("days")
    if not isinstance(days, list) or len(days) != num_days:
        return None
    out = []
    for i, d in enumerate(days):
        if not isinstance(d, dict) or not isinstance(d.get("tasks"), list) or not d["tasks"]:
            return None
        out.append({"day": i + 1, "focus": str(d.get("focus", "")), "tasks": [str(t) for t in d["tasks"]][:5]})
    return {"summary": str(data.get("summary", "")), "days": out}


async def generate_plan(
    llm: LLMClient,
    *,
    config: Dict[str, Any],
    interview_date: Optional[str],
    profile: Optional[Dict[str, Any]],
    weaknesses: List[str],
) -> Dict[str, Any]:
    num_days = days_until(interview_date)
    culture_id = config["culture"]
    flagged = [f["skill"] for f in (profile or {}).get("skill_check", {}).get("flagged", [])]
    culture = catalog.culture(culture_id)
    payload = {
        "company": config["company_label"],
        "culture_focus": culture["focus_areas"],
        "role": config["role"],
        "rounds": config["rounds"],
        "num_days": num_days,
        "skills": (profile or {}).get("parsed", {}).get("skills", []),
        "flagged_skills": flagged,
        "recurring_weaknesses": weaknesses,
    }
    system = (PROMPTS_DIR / "plan.txt").read_text(encoding="utf-8")
    plan = await llm_json(llm, json.dumps(payload), system, lambda d: _validate_plan(d, num_days))
    if plan:
        plan["generated_by"] = "llm"
    else:
        plan = fallback_plan(
            num_days=num_days, role=config["role"], culture_id=culture_id, flagged=flagged, weaknesses=weaknesses
        )
        plan["generated_by"] = "template"
    plan["num_days"] = num_days
    return plan
