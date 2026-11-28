"""Phase 0 verification tests for PrepWise API."""

import asyncio
from pathlib import Path
import httpx

import main as app_main
from config import Settings
from providers import build_providers


def test_phase0_health_auth_and_llm(tmp_path: Path):
    db_file = tmp_path / "test_prepwise.db"
    storage_dir = tmp_path / "storage"
    test_settings = Settings(
        database_path=str(db_file),
        storage_dir=str(storage_dir),
        llm_provider="mock",
    )
    app_main.settings = test_settings
    app_main.providers = build_providers(test_settings)
    app_main.providers.store.init_schema()
    app_main.providers.store.get_or_create_demo_user(
        email=test_settings.demo_user_email,
        name=test_settings.demo_user_name,
    )

    assert db_file.exists()

    async def run_requests():
        transport = httpx.ASGITransport(app=app_main.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            health_res = await client.get("/health")
            assert health_res.status_code == 200
            health_data = health_res.json()
            assert health_data["status"] == "ok"
            assert health_data["database"] == "connected"
            expected_tables = {"users", "profiles", "plans", "sessions", "turns", "scores", "weaknesses"}
            assert expected_tables.issubset(set(health_data["tables"]))

            login_res = await client.post("/auth/demo-login", json={})
            assert login_res.status_code == 200
            login_data = login_res.json()
            assert login_data["user"]["email"] == test_settings.demo_user_email
            assert login_data["token"].startswith("demo-token-")

            llm_res = await client.post("/health/llm-test", json={"prompt": "Say hello"})
            assert llm_res.status_code == 200
            llm_data = llm_res.json()
            assert llm_data["provider"] == "mock"
            assert "PrepWise" in llm_data["reply"]

    asyncio.run(run_requests())
