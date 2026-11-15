from __future__ import annotations

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import RedirectResponse

from db.repo import Repo
from ui.deps import render_template
from ui.services.ui_session_service import create_session_from_form

router = APIRouter(prefix="/sessions", tags=["sessions"])


@router.get("/new")
async def new_session(request: Request):
    return render_template(request, "session_new.html")


@router.post("/new")
async def create_session(request: Request, url: str | None = Form(default=None), youtube: str | None = Form(default=None), file: str | None = Form(default=None), text: str | None = Form(default=None), questions: int = Form(default=5), offline_grading: bool = Form(default=False)):
    repo = Repo()
    form = {
        "url": url,
        "youtube": youtube,
        "file": file,
        "text": text,
        "questions": questions,
        "offline_grading": offline_grading,
    }
    try:
        result = create_session_from_form(repo, form, offline_grading=offline_grading)
        session_id = result["session_id"]
        first_pending = repo.get_first_pending_question(session_id)
        if first_pending:
            return RedirectResponse(f"/sessions/{session_id}/questions/{first_pending['id']}", status_code=303)
        return RedirectResponse(f"/sessions/{session_id}/summary", status_code=303)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/resume")
async def resume_sessions(request: Request):
    repo = Repo()
    rows = repo.connect().execute("SELECT * FROM sessions ORDER BY id DESC LIMIT 20").fetchall()
    sessions = []
    for row in rows:
        first_pending = repo.get_first_pending_question(row["id"])
        total_questions = len(repo.list_session_questions(row["id"]))
        answered = sum(1 for q in repo.list_session_questions(row["id"]) if q["status"] == "answered")
        status = "complete" if total_questions and answered == total_questions else "in_progress"
        sessions.append(
            {
                "id": row["id"],
                "title": row["title"] or row["source_type"].title(),
                "source_type": row["source_type"],
                "status": status,
                "pending_count": sum(1 for q in repo.list_session_questions(row["id"]) if q["status"] == "pending"),
                "answered_count": answered,
                "continue_url": f"/sessions/{row['id']}/questions/{first_pending['id']}" if first_pending else f"/sessions/{row['id']}/summary",
                "button_label": "Continue" if first_pending else "Review summary",
            }
        )
    return render_template(request, "session_resume.html", sessions=sessions)
