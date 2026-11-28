import asyncio

import pytest

from providers.base import LLMClient
from providers.llm_cache import CachingLLMClient


class Flaky(LLMClient):
    provider_name = "flaky"
    model = "m"

    def __init__(self):
        self.fail = False
        self.calls = 0

    async def generate(self, prompt, **kw):
        self.calls += 1
        if self.fail:
            raise RuntimeError("down")
        return {"provider": "flaky", "model": "m", "used_fallback": False, "text": f"live:{prompt}"}

    async def generate_json(self, prompt, **kw):
        self.calls += 1
        if self.fail:
            raise RuntimeError("down")
        return {"provider": "flaky", "model": "m", "used_fallback": kw.get("fb", False), "data": {"p": prompt}}


def test_fallback_mode_serves_cache_only_on_failure(tmp_path):
    inner = Flaky()
    c = CachingLLMClient(inner, tmp_path / "c.json", "fallback")

    async def go():
        assert (await c.generate("hi"))["text"] == "live:hi"
        assert (await c.generate("hi"))["text"] == "live:hi" and inner.calls == 2  # still hits live
        inner.fail = True
        assert (await c.generate("hi"))["from_cache"] is True
        with pytest.raises(RuntimeError):
            await c.generate("never seen")
        # survives a restart
        again = CachingLLMClient(inner, tmp_path / "c.json", "fallback")
        assert (await again.generate("hi"))["from_cache"] is True

    asyncio.run(go())


def test_prefer_mode_skips_live_call(tmp_path):
    inner = Flaky()
    c = CachingLLMClient(inner, tmp_path / "c.json", "prefer")

    async def go():
        await c.generate_json("q")
        before = inner.calls
        assert (await c.generate_json("q"))["from_cache"] is True and inner.calls == before

    asyncio.run(go())
