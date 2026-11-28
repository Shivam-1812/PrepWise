"""Resume parsing: LLM extraction with a deterministic heuristic fallback."""

import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from providers.base import LLMClient

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
SECTION_ALIASES = {
    "summary": ("summary", "objective", "about", "profile"),
    "education": ("education", "academics", "academic background"),
    "experience": ("experience", "work experience", "employment", "internships", "work history"),
    "skills": ("skills", "technical skills", "core skills", "technologies"),
    "projects": ("projects", "personal projects", "academic projects"),
}
BULLETS = "•-*"


def empty_profile() -> Dict[str, Any]:
    return {"name": "", "email": "", "summary": "", "education": [], "experience": [], "skills": [], "projects": []}


def _as_list(value: Any) -> List[Any]:
    return value if isinstance(value, list) else []


def normalize_profile(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Coerce arbitrary LLM output into the profile schema."""
    out = empty_profile()
    for key in ("name", "email", "summary"):
        out[key] = str(raw.get(key) or "").strip()
    for item in _as_list(raw.get("education")):
        if isinstance(item, dict):
            out["education"].append({k: str(item.get(k) or "") for k in ("school", "degree", "year")})
    for item in _as_list(raw.get("experience")):
        if isinstance(item, dict):
            out["experience"].append({k: str(item.get(k) or "") for k in ("company", "role", "duration", "description")})
    seen = set()
    for skill in _as_list(raw.get("skills")):
        s = str(skill).strip()
        if s and s.lower() not in seen:
            seen.add(s.lower())
            out["skills"].append(s)
    for item in _as_list(raw.get("projects")):
        if isinstance(item, dict):
            out["projects"].append(
                {
                    "name": str(item.get("name") or ""),
                    "description": str(item.get("description") or ""),
                    "tech": [str(t).strip() for t in _as_list(item.get("tech")) if str(t).strip()],
                }
            )
    return out


def _section_key(line: str) -> Optional[str]:
    cleaned = re.sub(r"[^a-z ]", "", line.lower()).strip()
    for key, aliases in SECTION_ALIASES.items():
        if cleaned in aliases:
            return key
    return None


def _blocks(section_lines: List[str]) -> List[List[str]]:
    """Group lines into entries: a non-bullet line starts a new entry, bullets attach to it."""
    result: List[List[str]] = []
    for line in section_lines:
        is_bullet = line[:1] in BULLETS
        if is_bullet and result:
            result[-1].append(line.lstrip(BULLETS + " "))
        elif not is_bullet and result and len(result[-1]) == 1 and len(line) >= 60:
            result[-1].append(line)  # long line right after a title = description
        else:
            result.append([line.lstrip(BULLETS + " ")])
    return result


def heuristic_parse(text: str) -> Dict[str, Any]:
    """Section-based fallback used when no live LLM is available or its output is unusable."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    profile = empty_profile()
    if lines and len(lines[0].split()) <= 5 and "@" not in lines[0] and not _section_key(lines[0]):
        profile["name"] = lines[0]
    email = EMAIL_RE.search(text)
    profile["email"] = email.group(0) if email else ""

    sections: Dict[str, List[str]] = {k: [] for k in SECTION_ALIASES}
    current = None
    for line in lines:
        key = _section_key(line)
        if key:
            current = key
        elif current:
            sections[current].append(line)

    profile["summary"] = " ".join(sections["summary"])[:500]
    skills: List[str] = []
    for line in sections["skills"]:
        body = line.split(":", 1)[1] if ":" in line else line
        skills += [s.strip(BULLETS + " ") for s in re.split(r"[,;|•]", body)]
    profile["skills"] = [s for s in skills if s]

    for block in _blocks(sections["experience"]):
        profile["experience"].append(
            {"company": block[0], "role": "", "duration": "", "description": " ".join(block[1:])}
        )
    for block in _blocks(sections["projects"]):
        tech: List[str] = []
        m = re.search(r"(?:tech|stack|built with)[:\s]+(.+)", " ".join(block), re.IGNORECASE)
        if m:
            tech = [t.strip(" .") for t in re.split(r"[,;|]", m.group(1)) if t.strip(" .")]
        profile["projects"].append({"name": block[0], "description": " ".join(block[1:]), "tech": tech})
    for line in sections["education"]:
        profile["education"].append({"school": line, "degree": "", "year": ""})
    return profile


async def parse_resume_text(llm: LLMClient, text: str) -> Dict[str, Any]:
    """Return {"profile": ..., "parsed_by": "llm"|"heuristic"}."""
    system = (PROMPTS_DIR / "resume_parse.txt").read_text(encoding="utf-8")
    try:
        res = await llm.generate_json(f"RESUME TEXT:\n{text[:12000]}", system_prompt=system, temperature=0.1)
    except Exception:
        res = {"used_fallback": True, "data": {}}
    data = res.get("data") or {}
    if not res.get("used_fallback") and isinstance(data, dict) and ("skills" in data or "experience" in data):
        profile = normalize_profile(data)
        if profile["skills"] or profile["experience"] or profile["projects"]:
            return {"profile": profile, "parsed_by": "llm"}
    return {"profile": normalize_profile(heuristic_parse(text)), "parsed_by": "heuristic"}
