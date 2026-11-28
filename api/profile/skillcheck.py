"""Truthfulness & depth check: is each claimed skill backed by projects/experience?"""

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from providers.base import LLMClient

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"
DEPTHS = {"shallow", "ok", "strong"}


def _evidence_text(profile: Dict[str, Any]) -> str:
    parts = []
    for e in profile.get("experience", []):
        parts += [e.get("company", ""), e.get("role", ""), e.get("description", "")]
    for p in profile.get("projects", []):
        parts += [p.get("name", ""), p.get("description", ""), " ".join(p.get("tech", []))]
    return " ".join(parts).lower()


def heuristic_skill_check(profile: Dict[str, Any]) -> List[Dict[str, Any]]:
    evidence = _evidence_text(profile)
    results = []
    for skill in profile.get("skills", []):
        pattern = r"(?<![\w+#])" + re.escape(skill.lower()) + r"(?![\w+#])"
        hits = len(re.findall(pattern, evidence))
        depth = "shallow" if hits == 0 else "ok" if hits == 1 else "strong"
        note = (
            "Listed but not used in any project or experience entry."
            if hits == 0
            else f"Mentioned in {hits} project/experience {'entry' if hits == 1 else 'entries'}."
        )
        results.append({"skill": skill, "evidence_found": hits > 0, "depth": depth, "note": note})
    return results


def _normalize(llm_items: Any, skills: List[str]) -> Optional[List[Dict[str, Any]]]:
    if not isinstance(llm_items, list):
        return None
    by_name = {}
    for item in llm_items:
        if isinstance(item, dict) and item.get("skill"):
            depth = str(item.get("depth", "")).lower()
            by_name[str(item["skill"]).lower()] = {
                "skill": str(item["skill"]),
                "evidence_found": bool(item.get("evidence_found")),
                "depth": depth if depth in DEPTHS else "shallow",
                "note": str(item.get("note") or ""),
            }
    if not all(s.lower() in by_name for s in skills):
        return None
    return [by_name[s.lower()] for s in skills]


async def check_skills(llm: LLMClient, profile: Dict[str, Any]) -> Dict[str, Any]:
    """Return {"skills": [...], "flagged": [...], "checked_by": "llm"|"heuristic"}."""
    skills = profile.get("skills", [])
    results: Optional[List[Dict[str, Any]]] = None
    checked_by = "heuristic"
    if skills:
        system = (PROMPTS_DIR / "skill_check.txt").read_text(encoding="utf-8")
        prompt = json.dumps(
            {
                "claimed_skills": skills,
                "experience": profile.get("experience", []),
                "projects": profile.get("projects", []),
            }
        )
        try:
            res = await llm.generate_json(prompt, system_prompt=system, temperature=0.1)
            if not res.get("used_fallback"):
                results = _normalize((res.get("data") or {}).get("skills"), skills)
                if results:
                    checked_by = "llm"
        except Exception:
            results = None
    if results is None:
        results = heuristic_skill_check(profile)
    flagged = [r for r in results if not r["evidence_found"] or r["depth"] == "shallow"]
    return {"skills": results, "flagged": flagged, "checked_by": checked_by}
