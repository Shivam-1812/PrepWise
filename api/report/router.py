"""Phase 7 endpoints: report JSON, PDF, mock-rejection debrief, memory panel."""

from typing import Callable, Optional

from fastapi import APIRouter, Header, HTTPException, Response
from pydantic import BaseModel

from auth import make_current_user
from providers import ProviderRegistry
from report.debrief import review_reply
from report.pdf import render_report_pdf


class DebriefRequest(BaseModel):
    reply: Optional[str] = None


def build_router(get_providers: Callable[[], ProviderRegistry]) -> APIRouter:
    router = APIRouter(tags=["report"])
    current_user = make_current_user(get_providers)

    def load_report(user, session_id: str):
        providers = get_providers()
        session = providers.store.get_session(session_id)
        if not session or session["user_id"] != user["id"]:
            raise HTTPException(status_code=404, detail="Session not found.")
        scores = providers.store.get_scores(session_id)
        if not scores:
            raise HTTPException(status_code=404, detail="No report yet. End the session first.")
        return scores["report"]

    @router.get("/report/{session_id}")
    def report(session_id: str, authorization: Optional[str] = Header(None)):
        return load_report(current_user(authorization), session_id)

    @router.get("/report/{session_id}/pdf")
    def report_pdf(session_id: str, authorization: Optional[str] = Header(None)):
        data = render_report_pdf(load_report(current_user(authorization), session_id))
        return Response(content=data, media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="prepwise-report-{session_id}.pdf"'})

    @router.post("/report/{session_id}/debrief")
    def debrief(session_id: str, payload: DebriefRequest, authorization: Optional[str] = Header(None)):
        rep = load_report(current_user(authorization), session_id)
        out = {"rejection": rep["rejection"], "review": None}
        if payload.reply is not None:
            if len(payload.reply.split()) < 5:
                raise HTTPException(status_code=422, detail="Write a few sentences before asking for coaching.")
            out["review"] = review_reply(payload.reply)
        return out

    @router.get("/memory/{user_id}")
    def memory(user_id: str, authorization: Optional[str] = Header(None)):
        user = current_user(authorization)
        if user["id"] != user_id:
            raise HTTPException(status_code=403, detail="You can only view your own memory.")
        return {"weaknesses": get_providers().store.list_weaknesses(user_id)}

    return router
