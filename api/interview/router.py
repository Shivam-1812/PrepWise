"""Phase 3-4 endpoints: interview lifecycle, turns, coding, anti-cheat events."""

from typing import Any, Callable, Dict, List, Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from auth import make_current_user
from interview import service
from providers import ProviderRegistry
from report.builder import end_session


class StartRequest(BaseModel):
    plan_id: Optional[str] = None


class TurnRequest(BaseModel):
    session_id: str
    transcript: str = ""
    duration_sec: float = Field(0, ge=0, le=900)
    eye_contact_pct: Optional[float] = Field(None, ge=0, le=100)
    pause_count: Optional[int] = Field(None, ge=0)
    words: Optional[List[Dict[str, Any]]] = None
    interrupted: bool = False


class CodeRunRequest(BaseModel):
    session_id: str
    language: str
    source_code: str


class EventRequest(BaseModel):
    session_id: str
    type: str = Field(pattern="^(paste|tab_switch)$")


class EndRequest(BaseModel):
    session_id: str


def build_router(get_providers: Callable[[], ProviderRegistry]) -> APIRouter:
    router = APIRouter(prefix="/interview", tags=["interview"])
    current_user = make_current_user(get_providers)

    @router.post("/start")
    async def start(payload: StartRequest, authorization: Optional[str] = Header(None)):
        user = current_user(authorization)
        return await service.start_session(get_providers(), user, payload.plan_id)

    @router.post("/turn")
    async def turn(payload: TurnRequest, authorization: Optional[str] = Header(None)):
        user = current_user(authorization)
        return await service.handle_turn(get_providers(), user, payload.model_dump())

    @router.post("/code/run")
    async def code_run(payload: CodeRunRequest, authorization: Optional[str] = Header(None)):
        user = current_user(authorization)
        return await service.run_code(get_providers(), user, payload.model_dump())

    @router.post("/event")
    def event(payload: EventRequest, authorization: Optional[str] = Header(None)):
        user = current_user(authorization)
        return {"counts": service.log_event(get_providers(), user, payload.session_id, payload.type)}

    @router.get("/sessions")
    def sessions(authorization: Optional[str] = Header(None)):
        user = current_user(authorization)
        store = get_providers().store
        out = []
        for s in store.list_sessions(user["id"]):
            scores = store.get_scores(s["id"])
            out.append({"session_id": s["id"], "status": s["status"], "company": s["company"], "role": s["role"],
                        "persona": s["persona"], "started_at": s["started_at"], "ended_at": s["ended_at"],
                        "irs": scores["irs"] if scores else None})
        return {"sessions": out}

    @router.get("/session/{session_id}")
    def session(session_id: str, authorization: Optional[str] = Header(None)):
        user = current_user(authorization)
        providers = get_providers()
        return service.session_view(providers, service.load_active(providers, user, session_id))

    @router.post("/end")
    async def end(payload: EndRequest, authorization: Optional[str] = Header(None)):
        user = current_user(authorization)
        providers = get_providers()
        sess = service.load_active(providers, user, payload.session_id)
        if not providers.store.list_turns(sess["id"]):
            raise HTTPException(status_code=409, detail="Answer at least one question before ending the session.")
        return await end_session(providers, sess)

    return router
