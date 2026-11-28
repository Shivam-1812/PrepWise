"""Phases 2-7: planner, interview loop, coding verdicts, difficulty, analysis, memory, report, PDF."""

import asyncio
import io
from pathlib import Path

import httpx
import pdfplumber
import pytest

import main as app_main
from analysis.scoring import compute_irs
from analysis.speech import analyze_speech, confidence_index
from config import Settings
from demo_seed import RESUME
from interview import questions as Q
from interview.difficulty import DifficultyEngine
from providers import build_providers
from providers.code_runner import LocalCodeRunner

REFERENCE = {
    "reverse-words": "print(' '.join(input().split()[::-1]))",
    "two-sum": (
        "import sys\nd=sys.stdin.read().split('\\n')\na=list(map(int,d[0].split()));t=int(d[1]);s={}\n"
        "for i,x in enumerate(a):\n    if t-x in s:\n        print(s[t-x], i); break\n    s[x]=i\n"
    ),
    "valid-parentheses": (
        "s=input().strip();st=[];m={')':'(',']':'[','}':'{'}\nok=True\nfor c in s:\n"
        "    if c in '([{': st.append(c)\n    elif not st or st.pop()!=m[c]: ok=False;break\n"
        "print('true' if ok and not st else 'false')\n"
    ),
    "longest-unique-substring": (
        "s=input().strip();seen={};l=0;b=0\nfor r,c in enumerate(s):\n    if c in seen and seen[c]>=l: l=seen[c]+1\n"
        "    seen[c]=r;b=max(b,r-l+1)\nprint(b)\n"
    ),
    "kth-largest": "import sys\nd=sys.stdin.read().split('\\n')\na=sorted(map(int,d[0].split()),reverse=True)\nprint(a[int(d[1])-1])\n",
    "trapping-rain-water": (
        "a=list(map(int,input().split()));l,r=0,len(a)-1;lm=rm=w=0\nwhile l<r:\n    if a[l]<a[r]:\n"
        "        lm=max(lm,a[l]);w+=lm-a[l];l+=1\n    else:\n        rm=max(rm,a[r]);w+=rm-a[r];r-=1\nprint(w)\n"
    ),
}
WRONG = "print('nope')\n"
GOOD_FILLER = " Because of the trade-off, the complexity matters, for example in edge cases."


@pytest.fixture()
def env(tmp_path: Path):
    settings = Settings(database_path=str(tmp_path / "t.db"), storage_dir=str(tmp_path / "s"), llm_provider="mock",
                        code_runner_provider="local")
    app_main.settings = settings
    app_main.providers = build_providers(settings)
    app_main.providers.store.init_schema()
    user = app_main.providers.store.get_or_create_demo_user(settings.demo_user_email, settings.demo_user_name)
    return user, {"Authorization": f"Bearer demo-token-{user['id']}"}


def client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app_main.app), base_url="http://t", timeout=60)


def good_answer(q) -> str:
    entry = Q.bank_entry(q.get("id"))
    kws = " ".join(entry["keywords"]) if entry else "situation task action result team"
    return f"I would approach it like this: {kws}.{GOOD_FILLER}"


async def import_resume(c, h):
    r = await c.post("/profile/linkedin", headers=h, data={"text": RESUME})
    assert r.status_code == 200


async def make_plan(c, h, **kw):
    body = {"company": "amazon", "role": "SDE-1", "rounds": ["Technical", "Coding", "HR"], "persona": "strict"} | kw
    r = await c.post("/planner/generate", headers=h, json=body)
    assert r.status_code == 200, r.text
    return r.json()


async def run_interview(c, h, *, bad_topic_turn=None, eye=80, answer_fn=good_answer):
    s = (await c.post("/interview/start", headers=h, json={})).json()
    sid, q, turns, last = s["session_id"], s["current_question"], 0, None
    while q:
        if q["kind"] == "coding":
            code = REFERENCE[q["problem"]["id"]]
            run = await c.post("/interview/code/run", headers=h, json={"session_id": sid, "language": "python", "source_code": code})
            assert run.status_code == 200, run.text
            assert run.json()["passed"] == run.json()["total"]
            answer = "I used a loop because it keeps the complexity linear, O(n) time, which is the trade-off I wanted."
        elif bad_topic_turn is not None and turns == bad_topic_turn:
            answer = "I do not know."
        else:
            answer = answer_fn(q)
        last = (await c.post("/interview/turn", headers=h, json={
            "session_id": sid, "transcript": answer, "duration_sec": 30, "eye_contact_pct": eye, "pause_count": 0})).json()
        turns += 1
        q = last["next_question"]
        assert (q is None) == last["done"]
    return sid, s


def test_problem_bank_references_pass_and_wrong_fails():
    runner = LocalCodeRunner()

    async def go():
        for p in Q.problems():
            ok = await runner.run_code("python", REFERENCE[p["id"]], p["tests"])
            assert ok["passed_count"] == ok["total_count"], p["id"]
            bad = await runner.run_code("python", WRONG, p["tests"])
            assert bad["passed_count"] == 0, p["id"]
        err = await runner.run_code("python", "raise SystemExit(3)", [{"input": "", "expected": ""}])
        assert not err["results"][0]["passed"] and err["results"][0]["error"]
        loop = LocalCodeRunner(timeout_sec=1).run_code("python", "while True: pass", [{"input": "", "expected": ""}])
        assert "Time limit" in (await loop)["results"][0]["error"]

    asyncio.run(go())


def test_difficulty_scripted_path_and_hard_streak():
    e = DifficultyEngine(level="Medium")
    path = [e.step(c, True).new for c in ("true", "true", "false", "partial")]
    assert path == ["Hard", "Hard", "Medium", "Medium"]
    # hesitant-but-correct does not level up
    assert DifficultyEngine("Medium").step("true", False).new == "Medium"
    # floor and ceiling
    assert DifficultyEngine("Easy").step("false", True).new == "Easy"
    assert DifficultyEngine("Hard").step("true", True).new == "Hard"
    # 3 correct in a row at Hard -> Medium on a new topic
    h = DifficultyEngine(level="Hard")
    steps = [h.step("true", True) for _ in range(3)]
    assert [s.new for s in steps] == ["Hard", "Hard", "Medium"] and steps[2].topic_switch


def test_irs_formula():
    assert compute_irs(100, 100, 100, 100) == 100
    assert compute_irs(80, 60, 50, 40) == round(0.4 * 80 + 0.3 * 60 + 0.2 * 50 + 0.1 * 40, 1)


def test_nervous_scores_lower_than_calm():
    calm = analyze_speech("I would use a hash map because lookups are constant time and it keeps the whole pass linear.", 12)
    nervous = analyze_speech("Um I think like basically um you know it is like um a map or like uh something basically.", 12,
                             pause_count=4)
    assert confidence_index(85, calm) > confidence_index(20, nervous) + 30
    assert confidence_index(None, calm) > confidence_index(None, nervous)


def test_planner_changes_first_question_and_config(env):
    user, h = env

    async def go():
        async with client() as c:
            opts = (await c.get("/planner/options")).json()
            assert len(opts["companies"]) == 4 and len(opts["personas"]) == 4
            await import_resume(c, h)
            p1 = await make_plan(c, h, company="amazon", persona="strict")
            assert len(p1["plan"]["days"]) == p1["plan"]["num_days"] and p1["session_config"]["culture"] == "faang"
            q1 = (await c.post("/interview/start", headers=h, json={"plan_id": p1["id"]})).json()["current_question"]["text"]
            p2 = await make_plan(c, h, company="startup", persona="friendly", rounds=["Technical", "HR"])
            assert p2["session_config"]["culture"] == "startup"
            q2 = (await c.post("/interview/start", headers=h, json={"plan_id": p2["id"]})).json()["current_question"]["text"]
            assert q1 != q2
            assert "Include the scale" in q1 and "shipped" in q2
            latest = (await c.get(f"/planner/{user['id']}", headers=h)).json()
            assert latest["id"] == p2["id"]
            bad = await c.post("/planner/generate", headers=h, json={"company": "nope", "role": "SDE-1", "rounds": ["HR"], "persona": "friendly"})
            assert bad.status_code == 422

    asyncio.run(go())


def test_full_interview_report_pdf_and_memory(env):
    user, h = env

    async def go():
        async with client() as c:
            await import_resume(c, h)
            await make_plan(c, h)
            # session 1: second technical question answered badly -> weakness recorded
            sid, started = await run_interview(c, h, bad_topic_turn=1)
            assert started["question_budget"] == 7 and started["schedule"].count("Coding") == 1

            # refresh-safe: session state reloads from the server
            view = (await c.get(f"/interview/session/{sid}", headers=h)).json()
            assert view["turn_index"] == 7 and len(view["transcript"]) == 7 and view["current_question"] is None

            rep = (await c.post("/interview/end", headers=h, json={"session_id": sid})).json()
            s = rep["scores"]
            assert all(0 <= s[k] <= 100 for k in s)
            assert s["irs"] == compute_irs(s["technical"], s["communication"], s["confidence"], s["behavioral"])
            assert len(rep["per_question"]) == 7 and len(rep["radar"]) == 5
            assert rep["difficulty_path"][0] == started["difficulty"] and len(rep["difficulty_path"]) == 8
            assert rep["failure_replay"] and rep["failure_replay"][0]["better_answer"]
            assert rep["ats"]["score"] >= 0
            again = (await c.post("/interview/end", headers=h, json={"session_id": sid})).json()
            assert again["generated_at"] == rep["generated_at"]  # idempotent

            # stored with inputs so it can be recalculated
            scores = app_main.providers.store.get_scores(sid)
            assert scores["breakdown"]["weights"] and len(scores["breakdown"]["turn_metrics"]) == 7

            # PDF matches on-screen numbers
            pdf = await c.get(f"/report/{sid}/pdf", headers=h)
            assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
            text = pdfplumber.open(io.BytesIO(pdf.content)).pages[0].extract_text()
            assert f"{rep['irs']:.1f}" in text and f"{s['technical']:.1f}" in text

            # memory panel + second session targets the recorded weakness
            mem = (await c.get(f"/memory/{user['id']}", headers=h)).json()["weaknesses"]
            topic_tags = [w["tag"] for w in mem if w["tag"].startswith("topic:")]
            assert topic_tags
            second = (await c.post("/interview/start", headers=h, json={})).json()
            assert second["weaknesses"]
            first_answer = await c.post("/interview/turn", headers=h, json={
                "session_id": second["session_id"], "transcript": good_answer(second["current_question"]), "duration_sec": 30})
            nq = first_answer.json()["next_question"]
            assert first_answer.json()["memory_applied"] and f"topic:{nq['topic']}" in topic_tags

    asyncio.run(go())


def test_coding_wrong_solution_scores_lower_and_events_logged(env):
    user, h = env

    async def go():
        async with client() as c:
            await make_plan(c, h, rounds=["Coding"], company="google", persona="friendly")
            results = {}
            for label, use_ref in (("good", True), ("bad", False)):
                s = (await c.post("/interview/start", headers=h, json={})).json()
                sid, q = s["session_id"], s["current_question"]
                assert q["kind"] == "coding" and q["problem"]["starter_code"]["python"]
                assert len(q["problem"]["examples"]) == 2
                counts = (await c.post("/interview/event", headers=h, json={"session_id": sid, "type": "paste"})).json()["counts"]
                assert counts["paste"] == 1
                code = REFERENCE[q["problem"]["id"]] if use_ref else WRONG
                run = (await c.post("/interview/code/run", headers=h, json={"session_id": sid, "language": "python", "source_code": code})).json()
                assert (run["passed"] == run["total"]) is use_ref
                assert run["followup_question"] and all(r["hidden"] is (i >= 2) for i, r in enumerate(run["results"]))
                assert all(r["expected"] == "" for r in run["results"] if r["hidden"])
                t = (await c.post("/interview/turn", headers=h, json={
                    "session_id": sid, "transcript": "I used a loop because it is simple and linear in time.", "duration_sec": 20})).json()
                results[label] = t["evaluation"]["score"]
                assert t["next_question"] is not None  # coding-only schedule has two turns
            assert results["good"] > results["bad"] + 4

            bad_lang = await c.post("/interview/code/run", headers=h, json={"session_id": sid, "language": "ruby", "source_code": "x"})
            assert bad_lang.status_code == 422

    asyncio.run(go())


def test_errors_and_cross_user_isolation(env):
    user, h = env

    async def go():
        async with client() as c:
            assert (await c.post("/interview/start", headers=h, json={})).status_code == 409  # no plan yet
            assert (await c.post("/interview/start", json={})).status_code == 401
            await make_plan(c, h, rounds=["HR"])
            sid = (await c.post("/interview/start", headers=h, json={})).json()["session_id"]
            assert (await c.post("/interview/end", headers=h, json={"session_id": sid})).status_code == 409  # no turns
            assert (await c.get(f"/report/{sid}", headers=h)).status_code == 404  # not ended
            other = app_main.providers.store.get_or_create_demo_user("eve@example.com", "Eve")
            eh = {"Authorization": f"Bearer demo-token-{other['id']}"}
            assert (await c.get(f"/interview/session/{sid}", headers=eh)).status_code == 404
            assert (await c.post("/interview/turn", headers=eh, json={"session_id": sid, "transcript": "x"})).status_code == 404
            assert (await c.get(f"/memory/{user['id']}", headers=eh)).status_code == 403

    asyncio.run(go())


def test_debrief_and_seed(env):
    user, h = env

    async def go():
        async with client() as c:
            seeded = (await c.post("/demo/seed", headers=h)).json()
            assert seeded["created"] is True
            assert (await c.post("/demo/seed", headers=h)).json() == {"session_id": seeded["session_id"], "created": False}
            rep = (await c.get(f"/report/{seeded['session_id']}", headers=h)).json()
            assert rep["failure_replay"] and rep["roadmap"] and rep["integrity"]["events"] == {"tab_switch": 1}
            assert rep["difficulty_path"][:2] == ["Medium", "Hard"] or len(rep["difficulty_path"]) == 8
            mem = (await c.get(f"/memory/{user['id']}", headers=h)).json()["weaknesses"]
            assert any(w["tag"] == "resume:Rust" for w in mem)
            d = (await c.post(f"/report/{seeded['session_id']}/debrief", headers=h, json={})).json()
            assert d["review"] is None and d["rejection"]["reasons"]
            good = "Thank you for your time and for the feedback you can share. I respect the decision and would appreciate specific areas to improve so I can learn from this. I would love to stay in touch for future opportunities with your team."
            r = (await c.post(f"/report/{seeded['session_id']}/debrief", headers=h, json={"reply": good})).json()["review"]
            assert r["score"] == r["out_of"]
            bad = (await c.post(f"/report/{seeded['session_id']}/debrief", headers=h, json={"reply": "This is unfair and you are wrong about me."})).json()["review"]
            assert bad["score"] < 3

    asyncio.run(go())


def test_typed_only_session_reports_estimated_confidence(env):
    user, h = env

    async def go():
        async with client() as c:
            await import_resume(c, h)
            await make_plan(c, h, rounds=["Technical", "HR"])
            sid, _ = await run_interview(c, h)  # typed answers: duration_sec=0 would be sent as 30 here, so force typed below
            rep = (await c.post("/interview/end", headers=h, json={"session_id": sid})).json()
            return rep

    asyncio.run(go())

    async def typed():
        async with client() as c:
            s = (await c.post("/interview/start", headers=h, json={})).json()
            q = s["current_question"]
            while q:
                t = (await c.post("/interview/turn", headers=h, json={
                    "session_id": s["session_id"], "transcript": good_answer(q), "duration_sec": 0})).json()
                q = t["next_question"]
            return (await c.post("/interview/end", headers=h, json={"session_id": s["session_id"]})).json()

    rep = asyncio.run(typed())
    assert rep["scores"]["confidence"] == 50.0 and rep["notes"]
    assert not any("well-paced" in x for x in rep["strengths"])
