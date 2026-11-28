"""Exercise the live-LLM code paths with a scripted fake client (no network)."""

import asyncio
import json
from pathlib import Path

import httpx
import pytest

import main as app_main
from config import Settings
from demo_seed import RESUME
from providers import build_providers
from providers.base import LLMClient


class FakeLLM(LLMClient):
    provider_name = "fake"

    def __init__(self, mode: str = "good") -> None:
        self.mode = mode
        self.calls = 0

    async def generate(self, prompt, *, system_prompt=None, temperature=0.3, max_tokens=1024):
        return {"provider": "fake", "model": "fake", "used_fallback": False, "text": "ok"}

    async def generate_json(self, prompt, *, system_prompt=None, temperature=0.2):
        self.calls += 1
        if self.mode == "boom":
            raise RuntimeError("network down")
        if self.mode == "garbage":
            return {"used_fallback": False, "data": {"raw_text": "not json"}}
        sp = system_prompt or ""
        if "conducting a spoken mock interview" in sp:
            data = {"score": 8.0, "correct": "true", "feedback": "LLM feedback", "missing": [], "better_answer": "LLM better",
                    "topic": "arrays", "next_questions": {"easier": "EASIER Q", "same": "SAME Q", "harder": "HARDER Q", "new_topic": "NEW Q"}}
        elif "interview-preparation coach" in sp:
            n = json.loads(prompt)["num_days"]
            data = {"summary": "LLM plan", "days": [{"day": i + 1, "focus": f"f{i}", "tasks": ["t"]} for i in range(n)]}
        elif "review a candidate's code" in sp:
            data = {"correctness": "ok", "time_complexity": "O(n)", "space_complexity": "O(1)", "style": "fine",
                    "followup_question": "LLM followup?", "score": 7}
        else:
            data = {}
        return {"provider": "fake", "model": "fake", "used_fallback": False, "data": data}


@pytest.fixture()
def env(tmp_path: Path):
    def make(mode):
        settings = Settings(database_path=str(tmp_path / f"{mode}.db"), storage_dir=str(tmp_path / "s"), llm_provider="mock",
                            code_runner_provider="local")
        app_main.settings = settings
        app_main.providers = build_providers(settings)
        app_main.providers.llm = FakeLLM(mode)
        app_main.providers.store.init_schema()
        u = app_main.providers.store.get_or_create_demo_user(settings.demo_user_email, "Alex")
        return {"Authorization": f"Bearer demo-token-{u['id']}"}
    return make


def client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app_main.app), base_url="http://t", timeout=30)


async def setup(c, h):
    await c.post("/profile/linkedin", headers=h, data={"text": RESUME})
    p = await c.post("/planner/generate", headers=h, json={"company": "amazon", "role": "SDE-1",
                                                           "rounds": ["Technical", "HR"], "persona": "friendly"})
    return p.json()


def test_llm_evaluation_and_plan_used_when_valid(env):
    h = env("good")

    async def go():
        async with client() as c:
            plan = await setup(c, h)
            assert plan["plan"]["generated_by"] == "llm" and plan["plan"]["summary"] == "LLM plan"
            s = (await c.post("/interview/start", headers=h, json={})).json()
            t = (await c.post("/interview/turn", headers=h, json={"session_id": s["session_id"], "transcript": "an answer " * 20,
                                                                  "duration_sec": 30, "eye_contact_pct": 90})).json()
            assert t["evaluation"]["feedback"] == "LLM feedback" and t["evaluation"]["score"] == 8.0
            # correct + confident -> harder question chosen from the LLM's candidates
            assert t["transition"]["behaviour"] == "harder_followup" and "HARDER Q" in t["next_question"]["text"]
            assert t["next_question"]["source"] == "llm"

    asyncio.run(go())


def test_llm_invalid_output_falls_back_after_retry(env):
    h = env("garbage")

    async def go():
        async with client() as c:
            plan = await setup(c, h)
            assert plan["plan"]["generated_by"] == "template"
            s = (await c.post("/interview/start", headers=h, json={})).json()
            t = await c.post("/interview/turn", headers=h, json={"session_id": s["session_id"], "transcript": "an answer " * 20,
                                                                 "duration_sec": 30})
            assert t.status_code == 200 and t.json()["next_question"]["source"] == "bank"
            assert app_main.providers.llm.calls >= 2  # retried before falling back

    asyncio.run(go())


def test_llm_exception_does_not_break_interview(env):
    h = env("boom")

    async def go():
        async with client() as c:
            await setup(c, h)
            s = (await c.post("/interview/start", headers=h, json={})).json()
            t = await c.post("/interview/turn", headers=h, json={"session_id": s["session_id"], "transcript": "an answer " * 20,
                                                                 "duration_sec": 30})
            assert t.status_code == 200 and t.json()["evaluation"]["feedback"]

    asyncio.run(go())


def test_llm_code_review_used(env):
    h = env("good")

    async def go():
        async with client() as c:
            await c.post("/planner/generate", headers=h, json={"company": "google", "role": "SDE-1", "rounds": ["Coding"], "persona": "friendly"})
            s = (await c.post("/interview/start", headers=h, json={})).json()
            run = (await c.post("/interview/code/run", headers=h, json={"session_id": s["session_id"], "language": "python",
                                                                        "source_code": "print('x')"})).json()
            assert run["review"]["reviewed_by"] == "llm" and run["followup_question"] == "LLM followup?"

    asyncio.run(go())
