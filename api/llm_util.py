"""Helpers for LLM features that must degrade to deterministic fallbacks."""

from typing import Any, Callable, Dict, Optional

from providers.base import LLMClient


async def llm_json(
    llm: LLMClient,
    prompt: str,
    system: str,
    validate: Callable[[Dict[str, Any]], Optional[Dict[str, Any]]],
    *,
    attempts: int = 2,
    temperature: float = 0.2,
) -> Optional[Dict[str, Any]]:
    """Call the LLM for JSON; return validated data, or None so the caller uses its fallback.

    Retries once on invalid output. Returns None immediately when the provider is
    the mock/fallback client (no live model available).
    """
    for _ in range(attempts):
        try:
            res = await llm.generate_json(prompt, system_prompt=system, temperature=temperature)
        except Exception:
            continue
        if res.get("used_fallback"):
            return None
        data = res.get("data")
        if isinstance(data, dict):
            try:
                valid = validate(data)
            except Exception:
                valid = None
            if valid:
                return valid
    return None
