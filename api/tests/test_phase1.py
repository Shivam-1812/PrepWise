"""Phase 1 verification: resume parse, over-claimed skill flagging, baseline score."""

import asyncio
import io
import time
from pathlib import Path

import httpx
import pytest
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

import main as app_main
from config import Settings
from providers import build_providers
from profile.baseline import score_baseline

RESUME_LINES = [
    "Priya Sharma",
    "priya.sharma@example.com",
    "Summary",
    "Final-year computer science student interested in backend engineering.",
    "Skills",
    "Languages: Python, JavaScript, Rust",
    "Frameworks: React, FastAPI, Kubernetes",
    "Experience",
    "Backend Intern - Acme Corp (Jun 2026 - Aug 2026)",
    "- Built REST endpoints with Python and FastAPI serving 2k requests per day.",
    "- Wrote React dashboards for internal ops teams.",
    "Projects",
    "Campus Marketplace",
    "- Full-stack marketplace for students using React, FastAPI and Python. Tech: React, FastAPI, Python",
    "Education",
    "B.Tech Computer Science, State Institute of Technology, 2027",
]


def make_pdf(lines) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    y = 750
    for line in lines:
        c.drawString(50, y, line)
        y -= 16
    c.save()
    return buf.getvalue()


@pytest.fixture()
def client_ctx(tmp_path: Path):
    settings = Settings(
        database_path=str(tmp_path / "t.db"), storage_dir=str(tmp_path / "s"), llm_provider="mock"
    )
    app_main.settings = settings
    app_main.providers = build_providers(settings)
    app_main.providers.store.init_schema()
    user = app_main.providers.store.get_or_create_demo_user(settings.demo_user_email, settings.demo_user_name)
    return user, {"Authorization": f"Bearer demo-token-{user['id']}"}


def run(coro):
    return asyncio.run(coro)


def make_client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app_main.app), base_url="http://t")


def test_resume_upload_flags_overclaimed_skills(client_ctx):
    user, headers = client_ctx

    async def go():
        async with make_client() as c:
            start = time.time()
            r = await c.post(
                "/profile/resume", headers=headers, files={"file": ("resume.pdf", make_pdf(RESUME_LINES), "application/pdf")}
            )
            assert r.status_code == 200, r.text
            assert time.time() - start < 20
            body = r.json()
            parsed = body["parsed"]
            assert parsed["name"] == "Priya Sharma"
            assert parsed["email"] == "priya.sharma@example.com"
            assert {"Python", "React", "Rust", "Kubernetes"} <= set(parsed["skills"])
            assert parsed["projects"] and parsed["experience"]
            flagged = {f["skill"] for f in body["skill_check"]["flagged"]}
            assert {"Rust", "Kubernetes"} <= flagged
            assert "Python" not in flagged and "React" not in flagged

            g = await c.get(f"/profile/{user['id']}", headers=headers)
            assert g.status_code == 200 and g.json()["id"] == body["id"]

    run(go())


def test_linkedin_text_import_and_reupload_replaces_profile(client_ctx):
    user, headers = client_ctx
    text = "\n".join(RESUME_LINES)

    async def go():
        async with make_client() as c:
            a = await c.post("/profile/linkedin", headers=headers, data={"text": text})
            assert a.status_code == 200 and a.json()["source_type"] == "linkedin_text"
            b = await c.post("/profile/linkedin", headers=headers, data={"text": text})
            assert b.json()["id"] == a.json()["id"]  # one profile per user

    run(go())


def test_auth_and_validation_errors(client_ctx):
    user, headers = client_ctx

    async def go():
        async with make_client() as c:
            assert (await c.post("/profile/linkedin", data={"text": "x" * 50})).status_code == 401
            assert (await c.post("/profile/linkedin", headers=headers, data={"text": "short"})).status_code == 400
            bad = await c.post("/profile/resume", headers=headers, files={"file": ("r.pdf", b"not a pdf", "application/pdf")})
            assert bad.status_code == 422
            wrong = await c.post("/profile/resume", headers=headers, files={"file": ("r.docx", b"x", "application/x")})
            assert wrong.status_code == 415
            assert (await c.get(f"/profile/{user['id']}", headers=headers)).status_code == 404
            assert (await c.post("/profile/baseline", headers=headers, json={"text": "word " * 30})).status_code == 409
            assert (await c.get("/profile/usr_other", headers=headers)).status_code == 403

    run(go())


def test_baseline_endpoint_stores_score(client_ctx):
    user, headers = client_ctx
    answer = (
        "I am a final year student who enjoys building backend systems. Last summer I designed a caching layer "
        "that cut our response time in half, and I learned how to profile bottlenecks before optimising them. "
        "I want to grow into an engineer who owns reliability end to end."
    )

    async def go():
        async with make_client() as c:
            await c.post("/profile/linkedin", headers=headers, data={"text": "\n".join(RESUME_LINES)})
            r = await c.post("/profile/baseline", headers=headers, json={"text": answer, "duration_sec": 20})
            assert r.status_code == 200, r.text
            assert 0 < r.json()["baseline_score"] <= 100
            assert r.json()["baseline_feedback"]["words_per_minute"] > 0

    run(go())


def test_baseline_scoring_rewards_clean_speech():
    clean = (
        "I built a scheduling service for my college club. It reduced double bookings by sixty percent. "
        "I chose a queue based design because requests arrive in bursts and ordering matters."
    )
    messy = (
        "So um like basically I built like a thing, you know, um it was like basically a scheduler and uh "
        "like it was kind of good, I mean, um basically like yeah it worked sort of."
    )
    assert score_baseline(clean)["overall"] > score_baseline(messy)["overall"] + 10
    with pytest.raises(ValueError):
        score_baseline("too short")
