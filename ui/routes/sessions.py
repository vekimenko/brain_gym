from __future__ import annotations

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import RedirectResponse

from db.repo import Repo
from ui.deps import render_template
from ui.services.ui_session_service import create_session_from_form
from services.llm_client import choose_model_for_task, generate_question_bank, make_client
from services.offline_question_generator import generate_review_questions_offline

router = APIRouter(prefix="/sessions", tags=["sessions"])


@router.get("/new")
async def new_session(request: Request):
    return render_template(request, "session_new.html")


@router.post("/new")
async def create_session(request: Request, url: str | None = Form(default=None), youtube: str | None = Form(default=None), file: str | None = Form(default=None), text: str | None = Form(default=None), questions: int = Form(default=5), offline_grading: bool = Form(default=False), mode: str = Form(default="offline"), practice_mode: str = Form(default="offline")):
    repo = Repo()
    form = {
        "url": url,
        "youtube": youtube,
        "file": file,
        "text": text,
        "questions": questions,
        "offline_grading": offline_grading,
        "mode": mode,
        "practice_mode": practice_mode,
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


@router.get("/review/due")
async def due_reviews(request: Request):
    repo = Repo()
    due_items = repo.get_due_review_queue(limit=50)
    return render_template(request, "due_reviews.html", due_items=due_items)


@router.post("/review/create")
async def create_due_review(request: Request, questions: int = Form(default=5), offline_grading: bool = Form(default=False), mode: str = Form(default="offline")):
    repo = Repo()
    due_items = repo.get_due_review_queue(limit=50)
    if not due_items:
        raise HTTPException(status_code=404, detail="No weak points are due")

    source_session = repo.get_session_by_id(int(due_items[0]["session_id"]))
    if source_session is None:
        raise HTTPException(status_code=404, detail="Review source session not found")

    weak_points = list(dict.fromkeys(str(row["concept_key"]) for row in due_items if row["concept_key"]))
    if mode not in {"live", "offline"}:
        raise HTTPException(status_code=422, detail="Review mode must be live or offline")
    try:
        if mode == "offline":
            offline_grading = True
            batch = generate_review_questions_offline(source_session["article_text"], questions, weak_points)
        else:
            client = make_client()
            model = choose_model_for_task("generate", None)
            batch = generate_question_bank(client, model, source_session["article_text"], questions, weak_points)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    review_id = repo.create_session(
        mode="review",
        source_type=source_session["source_type"],
        source_value=source_session["source_value"],
        article_text=source_session["article_text"],
        title=f"Due review: {source_session['title'] or 'session'}",
        config={"source_session_id": int(source_session["id"]), "weak_points": weak_points, "offline_grading": offline_grading, "offline_generation": mode == "offline", "review_mode": mode},
    )
    for index, question in enumerate(batch, start=1):
        key_points = question.get("key_points") or []
        repo.add_question(review_id, index, question.get("level", "recall"), question.get("question", ""), question.get("ideal_answer", ""), None, key_points)

    first_pending = repo.get_first_pending_question(review_id)
    if first_pending:
        return RedirectResponse(f"/sessions/{review_id}/questions/{first_pending['id']}", status_code=303)
    return RedirectResponse(f"/sessions/{review_id}/summary", status_code=303)


@router.get("/resume")
async def resume_sessions(request: Request):
    repo = Repo()
    rows = repo.connect().execute("SELECT * FROM sessions ORDER BY id DESC LIMIT 20").fetchall()
    sessions = []
    for row in rows:
        first_pending = repo.get_first_pending_question(row["id"])
        total_questions = len(repo.list_session_questions(row["id"]))
        answered = sum(1 for q in repo.list_session_questions(row["id"]) if q["status"] == "answered")
        status = "closed" if row["status"] == "closed" else ("complete" if total_questions and answered == total_questions else "in_progress")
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
