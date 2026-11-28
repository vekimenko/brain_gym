from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from db.repo import Repo
from ui.services.ui_session_service import create_session_from_form, get_session_summary

router = APIRouter(prefix="/api", tags=["api"])


class CreateSessionRequest(BaseModel):
    url: str | None = None
    youtube: str | None = None
    file: str | None = None
    text: str | None = None
    questions: int = 5
    offline_grading: bool = False
    mode: str = "offline"
    practice_mode: str = "offline"


@router.post("/sessions")
async def create_api_session(payload: CreateSessionRequest):
    repo = Repo()
    form: dict[str, Any] = payload.model_dump()
    try:
        return create_session_from_form(repo, form, offline_grading=payload.offline_grading)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/sessions")
async def list_api_sessions():
    repo = Repo()
    conn = repo.connect()
    rows = conn.execute("SELECT id, mode, title, status, source_type, created_at, updated_at FROM sessions ORDER BY id DESC LIMIT 50").fetchall()
    conn.close()
    return {"sessions": [dict(row) for row in rows]}


@router.get("/sessions/{session_id}/summary")
async def api_session_summary(session_id: int):
    repo = Repo()
    if repo.get_session_by_id(session_id) is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return get_session_summary(repo, session_id)


@router.get("/review/due")
async def api_due_reviews():
    repo = Repo()
    return {"due_items": [dict(row) for row in repo.get_due_review_queue(limit=100)]}
