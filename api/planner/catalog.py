"""Loads editable prompt/config files: culture profiles, company presets, personas."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"


@lru_cache
def companies_file() -> Dict[str, Any]:
    return json.loads((PROMPTS_DIR / "companies.json").read_text(encoding="utf-8"))


@lru_cache
def culture(culture_id: str) -> Dict[str, Any]:
    return json.loads((PROMPTS_DIR / "culture" / f"{culture_id}.json").read_text(encoding="utf-8"))


def company(company_id: str) -> Dict[str, Any]:
    for c in companies_file()["companies"]:
        if c["id"] == company_id:
            return c
    raise KeyError(company_id)


def persona_ids() -> List[str]:
    return [p["id"] for p in companies_file()["personas"]]


def persona_prompt(persona_id: str, bias_trait: str = "") -> str:
    text = (PROMPTS_DIR / "personas" / f"{persona_id}.txt").read_text(encoding="utf-8")
    return text.replace("{bias_trait}", bias_trait or "a non-traditional background")


def options() -> Dict[str, Any]:
    f = companies_file()
    return {
        "companies": [{"id": c["id"], "label": c["label"], "culture": c["culture"]} for c in f["companies"]],
        "roles": f["roles"],
        "rounds": f["rounds"],
        "personas": f["personas"],
        "bias_traits": f["bias_traits"],
    }
