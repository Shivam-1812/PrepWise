"""ATS score card: one LLM call (resume vs role) with a keyword-based fallback."""

import json
import re
from typing import Any, Dict, Optional

from llm_util import llm_json
from providers.base import LLMClient

ROLE_KEYWORDS = {
    "SDE-1": ["python", "java", "javascript", "c++", "data structures", "algorithms", "sql", "git", "api", "react", "rest", "oop", "testing"],
    "Data Analyst": ["sql", "python", "excel", "tableau", "power bi", "statistics", "pandas", "dashboard", "a/b testing", "visualization"],
}


def _resume_text(profile: Dict[str, Any]) -> str:
    p = profile["parsed"]
    parts = [p.get("summary", ""), " ".join(p.get("skills", []))]
    parts += [f"{e.get('company', '')} {e.get('role', '')} {e.get('description', '')}" for e in p.get("experience", [])]
    parts += [f"{x.get('name', '')} {x.get('description', '')} {' '.join(x.get('tech', []))}" for x in p.get("projects", [])]
    return " ".join(parts)


def heuristic_ats(profile: Dict[str, Any], role: str) -> Dict[str, Any]:
    text = _resume_text(profile).lower()
    keywords = ROLE_KEYWORDS.get(role, ROLE_KEYWORDS["SDE-1"])
    hits = [k for k in keywords if k in text]
    missing = [k for k in keywords if k not in text]
    p = profile["parsed"]
    checks = {
        "has_email": bool(p.get("email")),
        "has_projects": bool(p.get("projects")),
        "has_experience_or_education": bool(p.get("experience") or p.get("education")),
        "quantified_impact": bool(re.search(r"\d+\s*(%|percent|x\b|users|requests|ms)", text)),
    }
    score = 70 * len(hits) / len(keywords) + 7.5 * sum(checks.values())
    tips = [f"Add evidence of: {', '.join(missing[:4])} if you genuinely have it." ] if missing else []
    if not checks["quantified_impact"]:
        tips.append("Quantify impact (e.g. 'cut latency by 30%').")
    return {"score": round(score), "matched_keywords": hits, "missing_keywords": missing, "checks": checks,
            "tips": tips, "generated_by": "keywords"}


async def ats_card(llm: LLMClient, profile: Optional[Dict[str, Any]], role: str) -> Optional[Dict[str, Any]]:
    if not profile:
        return None
    system = ("You are an ATS resume screener. Score the resume against the role from 0-100. Return ONLY JSON: "
              "{\"score\": number, \"matched_keywords\": [string], \"missing_keywords\": [string], \"tips\": [string]}")
    llm_card = await llm_json(
        llm, json.dumps({"role": role, "resume": _resume_text(profile)[:6000]}), system,
        lambda d: {"score": round(float(d["score"])), "matched_keywords": [str(x) for x in d["matched_keywords"]][:12],
                   "missing_keywords": [str(x) for x in d["missing_keywords"]][:12], "tips": [str(x) for x in d["tips"]][:5],
                   "checks": {}, "generated_by": "llm"})
    return llm_card or heuristic_ats(profile, role)
