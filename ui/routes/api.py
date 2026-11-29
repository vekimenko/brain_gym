from __future__ import annotations

from typing import Any

import json

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from db.repo import Repo
from ui.services.ui_session_service import answer_question, create_session_from_form, get_session_summary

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


class AnswerRequest(BaseModel):
    answer: str


@router.get("/sessions/{session_id}/questions/{question_id}")
async def api_question(session_id: int, question_id: int):
    repo = Repo()
    session = repo.get_session_by_id(session_id)
    question = repo.get_question_by_id(question_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if question is None or question["session_id"] != session_id:
        raise HTTPException(status_code=404, detail="Question not found")
    return {
        "session": dict(session),
        "question": dict(question),
        "attempt_history": [dict(row) for row in repo.get_attempt_history(question_id)],
    }


@router.post("/sessions/{session_id}/questions/{question_id}/answer")
async def api_answer(session_id: int, question_id: int, payload: AnswerRequest):
    repo = Repo()
    session = repo.get_session_by_id(session_id)
    question = repo.get_question_by_id(question_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if question is None or question["session_id"] != session_id:
        raise HTTPException(status_code=404, detail="Question not found")

    offline_grading = False
    try:
        offline_grading = bool(json.loads(session["config_json"] or "{}").get("offline_grading", False))
    except Exception:
        pass

    try:
        result = answer_question(
            repo,
            question_id,
            payload.answer,
            offline_grading=offline_grading,
            article=session["article_text"],
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    next_question = repo.get_first_pending_question(session_id)
    return {
        **result,
        "attempt_history": [dict(row) for row in repo.get_attempt_history(question_id)],
        "next_question_id": next_question["id"] if next_question else None,
    }


@router.get("/sessions/resume")
async def api_resume_sessions():
    repo = Repo()
    conn = repo.connect()
    rows = conn.execute("SELECT * FROM sessions ORDER BY id DESC LIMIT 20").fetchall()
    conn.close()
    sessions = []
    for row in rows:
        total = len(repo.list_session_questions(row["id"]))
        answered = sum(1 for question in repo.list_session_questions(row["id"] ) if question["status"] == "answered")
        pending = repo.get_first_pending_question(row["id"])
        sessions.append({
            "id": row["id"],
            "title": row["title"] or row["source_type"].title(),
            "mode": row["mode"],
            "source_type": row["source_type"],
            "status": "complete" if total and answered == total else "in_progress",
            "pending_count": total - answered,
            "answered_count": answered,
            "continue_question_id": pending["id"] if pending else None,
        })
    return {"sessions": sessions}


@router.get("/review/due")
async def api_due_reviews():
    repo = Repo()
    return {"due_items": [dict(row) for row in repo.get_due_review_queue(limit=100)]}


class CreateDueReviewRequest(BaseModel):
    questions: int = 5
    offline_grading: bool = False


@router.post("/review/due")
async def api_create_due_review(payload: CreateDueReviewRequest):
    from services.llm_client import choose_model_for_task, generate_question_bank, make_client

    repo = Repo()
    due_items = repo.get_due_review_queue(limit=100)
    if not due_items:
        raise HTTPException(status_code=404, detail="No weak points are due")

    source_session = repo.get_session_by_id(int(due_items[0]["session_id"]))
    if source_session is None:
        raise HTTPException(status_code=404, detail="Review source session not found")

    weak_points = list(dict.fromkeys(str(row["concept_key"]) for row in due_items if row["concept_key"]))
    try:
        client = make_client()
        model = choose_model_for_task("generate", None)
        batch = generate_question_bank(client, model, source_session["article_text"], payload.questions, weak_points)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    review_id = repo.create_session(
        mode="review",
        source_type=source_session["source_type"],
        source_value=source_session["source_value"],
        article_text=source_session["article_text"],
        title=f"Due review: {source_session['title'] or 'session'}",
        config={"weak_points": weak_points, "offline_grading": payload.offline_grading},
    )
    for index, question in enumerate(batch, start=1):
        repo.add_question(
            review_id,
            index,
            question.get("level", "recall"),
            question.get("question", ""),
            question.get("ideal_answer", ""),
            None,
            question.get("key_points") or [],
        )

    first_pending = repo.get_first_pending_question(review_id)
    return {
        "session_id": review_id,
        "question_count": len(batch),
        "first_question_id": first_pending["id"] if first_pending else None,
    }
