"""PrepWise FastAPI application entrypoint."""

from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from config import get_settings
from auth import make_current_user
from demo_seed import seed_demo
from interview.router import build_router as build_interview_router
from planner.router import build_router as build_planner_router
from profile.router import build_router as build_profile_router
from report.router import build_router as build_report_router
from providers import ProviderRegistry, build_providers

settings = get_settings()
providers: ProviderRegistry = build_providers(settings)


@asynccontextmanager
async def lifespan(app: FastAPI):
    del app
    providers.store.init_schema()
    providers.store.get_or_create_demo_user(
        email=settings.demo_user_email,
        name=settings.demo_user_name,
    )
    yield


app = FastAPI(
    title="PrepWise API",
    version="0.1.0",
    description="AI mock interviewer prototype backend",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(build_profile_router(lambda: providers))
app.include_router(build_planner_router(lambda: providers))
app.include_router(build_interview_router(lambda: providers))
app.include_router(build_report_router(lambda: providers))
_current_user = make_current_user(lambda: providers)


class DemoLoginRequest(BaseModel):
    email: Optional[str] = None
    name: Optional[str] = None


class LLMTestRequest(BaseModel):
    prompt: str = "Reply with 'PrepWise LLM ready' and give one 1-sentence interview tip."


@app.get("/health")
def health():
    db_ok = providers.store.health_check()
    tables = providers.store.list_tables() if hasattr(providers.store, "list_tables") else []
    return {
        "status": "ok" if db_ok else "degraded",
        "app": "prepwise-api",
        "database": "connected" if db_ok else "error",
        "tables": tables,
        "providers": {
            "llm": providers.llm.provider_name,
            "stt": providers.stt.provider_name,
            "tts": providers.tts.provider_name,
            "code_runner": providers.code_runner.provider_name,
            "storage": providers.storage.provider_name,
            "store": providers.store.provider_name,
        },
    }


@app.post("/auth/demo-login")
def demo_login(payload: Optional[DemoLoginRequest] = None):
    email = (payload.email if payload and payload.email else settings.demo_user_email).strip()
    name = (payload.name if payload and payload.name else settings.demo_user_name).strip()
    if not email or not name:
        raise HTTPException(status_code=400, detail="Email and name are required")
    user = providers.store.get_or_create_demo_user(email=email, name=name)
    return {
        "user": user,
        "token": f"demo-token-{user['id']}",
    }


@app.post("/health/llm-test")
async def llm_test(payload: Optional[LLMTestRequest] = None):
    prompt = payload.prompt if payload else "Reply with 'PrepWise LLM ready' and give one 1-sentence interview tip."
    try:
        result = await providers.llm.generate(
            prompt,
            system_prompt="You are PrepWise, a concise AI technical interview coach.",
            max_tokens=120,
        )
        return {
            "provider": result["provider"],
            "model": result["model"],
            "used_fallback": result["used_fallback"],
            "reply": result["text"],
        }
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"LLM provider call failed: {exc}") from exc


@app.post("/demo/seed")
async def demo_seed(authorization: Optional[str] = Header(None)):
    """Load a finished sample session (profile, plan, report, memory) for the signed-in user."""
    if settings.app_env != "development":
        raise HTTPException(status_code=403, detail="Demo seeding is only available in development.")
    return await seed_demo(providers, _current_user(authorization))
