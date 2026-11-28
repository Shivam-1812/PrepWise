"""Phase 2 endpoints: options, plan generation, latest plan."""

from typing import Callable, List, Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from auth import make_current_user
from planner import catalog
from planner.generator import build_session_config, generate_plan
from providers import ProviderRegistry


class PlanRequest(BaseModel):
    company: str
    role: str
    rounds: List[str] = Field(min_length=1)
    persona: str
    interview_date: Optional[str] = None
    bias_trait: str = ""


def build_router(get_providers: Callable[[], ProviderRegistry]) -> APIRouter:
    router = APIRouter(prefix="/planner", tags=["planner"])
    current_user = make_current_user(get_providers)

    @router.get("/options")
    def options():
        return catalog.options()

    @router.post("/generate")
    async def generate(payload: PlanRequest, authorization: Optional[str] = Header(None)):
        user = current_user(authorization)
        opts = catalog.options()
        if payload.company not in {c["id"] for c in opts["companies"]}:
            raise HTTPException(status_code=422, detail=f"Unknown company '{payload.company}'.")
        if payload.role not in opts["roles"]:
            raise HTTPException(status_code=422, detail=f"Unknown role '{payload.role}'.")
        if payload.persona not in catalog.persona_ids():
            raise HTTPException(status_code=422, detail=f"Unknown persona '{payload.persona}'.")
        bad_rounds = [r for r in payload.rounds if r not in opts["rounds"]]
        if bad_rounds:
            raise HTTPException(status_code=422, detail=f"Unknown rounds: {', '.join(bad_rounds)}.")

        providers = get_providers()
        config = build_session_config(
            company_id=payload.company,
            role=payload.role,
            rounds=[r for r in opts["rounds"] if r in payload.rounds],
            persona=payload.persona,
            bias_trait=payload.bias_trait,
        )
        profile = providers.store.get_profile(user["id"])
        weaknesses = [w["tag"] for w in providers.store.list_weaknesses(user["id"], limit=3)]
        plan = await generate_plan(
            providers.llm, config=config, interview_date=payload.interview_date, profile=profile, weaknesses=weaknesses
        )
        return providers.store.save_plan(
            user["id"],
            company=config["company_label"],
            role=payload.role,
            rounds=config["rounds"],
            interview_date=payload.interview_date,
            persona=payload.persona,
            culture=config["culture"],
            plan=plan,
            session_config=config,
        )

    @router.get("/{user_id}")
    def latest(user_id: str, authorization: Optional[str] = Header(None)):
        user = current_user(authorization)
        if user["id"] != user_id:
            raise HTTPException(status_code=403, detail="You can only view your own plan.")
        plan = get_providers().store.get_latest_plan(user_id)
        if not plan:
            raise HTTPException(status_code=404, detail="No plan yet. Generate one first.")
        return plan

    return router
