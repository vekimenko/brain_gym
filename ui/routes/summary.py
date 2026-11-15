from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from db.repo import Repo
from ui.deps import render_template
from ui.services.ui_session_service import get_session_summary

router = APIRouter(prefix="/sessions", tags=["summary"])


@router.get("/{session_id}/summary")
async def session_summary(request: Request, session_id: int):
    repo = Repo()
    session = repo.get_session_by_id(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    summary = get_session_summary(repo, session_id)
    return render_template(request, "summary.html", session=session, summary=summary)
