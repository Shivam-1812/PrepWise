"""Caching wrapper around any LLMClient, for demo reliability and cost control.

Modes (LLM_CACHE env):
  off      - no caching
  fallback - (default) cache every live success; serve the cached answer only if the live call fails
  prefer   - serve cached answers first (fast, deterministic replay of a rehearsed demo script)
Mock/fallback responses are never cached.
"""

import hashlib
import json
import threading
from pathlib import Path
from typing import Any, Dict, Optional

from providers.base import LLMClient


class CachingLLMClient(LLMClient):
    def __init__(self, inner: LLMClient, cache_file: str | Path, mode: str = "fallback") -> None:
        self.inner = inner
        self.mode = mode
        self.provider_name = inner.provider_name
        self._path = Path(cache_file)
        self._lock = threading.Lock()
        self._cache: Dict[str, Any] = {}
        try:
            self._cache = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self._cache = {}

    def _key(self, kind: str, prompt: str, system: Optional[str]) -> str:
        return hashlib.sha256(json.dumps([kind, getattr(self.inner, "model", ""), system, prompt]).encode()).hexdigest()

    def _save(self, key: str, value: Dict[str, Any]) -> None:
        with self._lock:
            self._cache[key] = value
            try:
                self._path.parent.mkdir(parents=True, exist_ok=True)
                self._path.write_text(json.dumps(self._cache), encoding="utf-8")
            except OSError:
                pass  # cache is best-effort

    async def _call(self, kind: str, prompt: str, system: Optional[str], fn) -> Dict[str, Any]:
        key = self._key(kind, prompt, system)
        if self.mode == "prefer" and key in self._cache:
            return {**self._cache[key], "from_cache": True}
        try:
            res = await fn()
        except Exception:
            if key in self._cache:
                return {**self._cache[key], "from_cache": True}
            raise
        if not res.get("used_fallback"):
            self._save(key, res)
        return res

    async def generate(self, prompt, *, system_prompt=None, temperature=0.3, max_tokens=1024):
        return await self._call("text", prompt, system_prompt, lambda: self.inner.generate(
            prompt, system_prompt=system_prompt, temperature=temperature, max_tokens=max_tokens))

    async def generate_json(self, prompt, *, system_prompt=None, temperature=0.2):
        return await self._call("json", prompt, system_prompt, lambda: self.inner.generate_json(
            prompt, system_prompt=system_prompt, temperature=temperature))
