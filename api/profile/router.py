"""Phase 1 endpoints: resume/LinkedIn import, skill check, baseline score."""

from typing import Any, Callable, Dict, Optional

from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile
from pydantic import BaseModel

from profile.baseline import score_baseline
from profile.extract import ExtractionError, extract_pdf_text
from profile.parser import parse_resume_text
from profile.skillcheck import check_skills
from providers import ProviderRegistry

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MIN_TEXT_CHARS = 30


class BaselineRequest(BaseModel):
    text: str
    duration_sec: Optional[float] = None


def build_router(get_providers: Callable[[], ProviderRegistry]) -> APIRouter:
    router = APIRouter(prefix="/profile", tags=["profile"])

    def current_user(authorization: Optional[str]) -> Dict[str, Any]:
        token = (authorization or "").removeprefix("Bearer ").strip()
        if not token.startswith("demo-token-"):
            raise HTTPException(status_code=401, detail="Sign in first (missing or invalid token).")
        user = get_providers().store.get_user(token.removeprefix("demo-token-"))
        if not user:
            raise HTTPException(status_code=401, detail="Unknown user for this token.")
        return user

    async def read_text(file: Optional[UploadFile], text: Optional[str]) -> str:
        if file is not None and file.filename:
            data = await file.read()
            if len(data) > MAX_UPLOAD_BYTES:
                raise HTTPException(status_code=413, detail="File too large (max 5 MB).")
            if not file.filename.lower().endswith(".pdf"):
                raise HTTPException(status_code=415, detail="Only PDF files are supported.")
            try:
                return extract_pdf_text(data)
            except ExtractionError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
        if text and len(text.strip()) >= MIN_TEXT_CHARS:
            return text.strip()
        raise HTTPException(status_code=400, detail="Provide a PDF file or at least a few lines of text.")

    async def ingest(user: Dict[str, Any], source_type: str, raw_text: str) -> Dict[str, Any]:
        providers = get_providers()
        parsed = await parse_resume_text(providers.llm, raw_text)
        skill_check = await check_skills(providers.llm, parsed["profile"])
        skill_check["parsed_by"] = parsed["parsed_by"]
        return providers.store.save_profile(
            user["id"],
            source_type=source_type,
            raw_text=raw_text,
            parsed=parsed["profile"],
            skill_check=skill_check,
        )

    @router.post("/resume")
    async def upload_resume(file: UploadFile = File(...), authorization: Optional[str] = Header(None)):
        user = current_user(authorization)
        return await ingest(user, "resume_pdf", await read_text(file, None))

    @router.post("/linkedin")
    async def import_linkedin(
        text: Optional[str] = Form(None),
        file: Optional[UploadFile] = File(None),
        authorization: Optional[str] = Header(None),
    ):
        user = current_user(authorization)
        source = "linkedin_pdf" if file is not None and file.filename else "linkedin_text"
        return await ingest(user, source, await read_text(file, text))

    @router.get("/{user_id}")
    def get_profile(user_id: str, authorization: Optional[str] = Header(None)):
        user = current_user(authorization)
        if user["id"] != user_id:
            raise HTTPException(status_code=403, detail="You can only view your own profile.")
        profile = get_providers().store.get_profile(user_id)
        if not profile:
            raise HTTPException(status_code=404, detail="No profile yet. Upload a resume first.")
        return profile

    @router.post("/baseline")
    def submit_baseline(payload: BaselineRequest, authorization: Optional[str] = Header(None)):
        user = current_user(authorization)
        store = get_providers().store
        if not store.get_profile(user["id"]):
            raise HTTPException(status_code=409, detail="Upload a resume before the baseline chat.")
        try:
            result = score_baseline(payload.text, payload.duration_sec)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        return store.save_baseline(user["id"], result["overall"], result)

    return router
