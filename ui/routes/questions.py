from __future__ import annotations

import json

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from db.repo import Repo
from ui.deps import render_template
from ui.services.ui_session_service import answer_question

router = APIRouter(prefix="/sessions", tags=["questions"])


@router.get("/{session_id}/questions/{question_id}")
async def question_view(request: Request, session_id: int, question_id: int):
    repo = Repo()
    session = repo.get_session_by_id(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    question = repo.get_question_by_id(question_id)
    if question is None or question["session_id"] != session_id:
        raise HTTPException(status_code=404, detail="Question not found")
    attempt_history = repo.get_attempt_history(question_id)
    return render_template(request, "question.html", session=session, question=dict(question), qid=question_id, attempt_history=attempt_history)


@router.post("/{session_id}/questions/{question_id}/answer")
async def answer_question_view(request: Request, session_id: int, question_id: int, answer: str = Form(...)):
    repo = Repo()
    question = repo.get_question_by_id(question_id)
    if question is None or question["session_id"] != session_id:
        raise HTTPException(status_code=404, detail="Question not found")

    session = repo.get_session_by_id(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    config = session["config_json"] or "{}"
    offline_grading = False
    try:
        session_config = json.loads(config)
    except Exception:
        session_config = {}
    offline_grading = bool(
        session_config.get("offline_grading", False)
        and (
            session["mode"] == "offline"
            or (
                session["mode"] == "mixed"
                and session_config.get("practice_mode", "offline") == "offline"
            )
        )
    )

    result = answer_question(repo, question_id, answer, offline_grading=offline_grading, article=session["article_text"])
    current_grade = result.get("grade", {})
    missed_points = current_grade.get("missed_points", []) or []
    attempt_history = repo.get_attempt_history(question_id)
    if result["status"] == "answered":
        next_question = repo.get_first_pending_question(session_id)
        if next_question:
            current_question = dict(question)
            current_question["question_index"] = current_question.get("question_index", 1)
            if request.headers.get("hx-request") == "true":
                return HTMLResponse(
                    render_template(
                        request,
                        "partials/score_card.html",
                        grade=current_grade,
                        missed_points=missed_points,
                        session=session,
                        question=current_question,
                        next_url=f"/sessions/{session_id}/questions/{next_question['id']}",
                        attempt_history=attempt_history,
                    ).body.decode("utf-8")
                )
            return RedirectResponse(f"/sessions/{session_id}/questions/{next_question['id']}", status_code=303)
        if request.headers.get("hx-request") == "true":
            return HTMLResponse(
                render_template(
                    request,
                    "partials/score_card.html",
                    grade=current_grade,
                    missed_points=missed_points,
                    session=session,
                    question=dict(question),
                    next_url=f"/sessions/{session_id}/summary",
                    attempt_history=attempt_history,
                ).body.decode("utf-8")
            )
        return RedirectResponse(f"/sessions/{session_id}/summary", status_code=303)

    if request.headers.get("hx-request") == "true":
        return HTMLResponse(
            render_template(
                request,
                "partials/score_card.html",
                grade={},
                missed_points=[],
                session=session,
                question=dict(question),
                next_url=f"/sessions/{session_id}/summary",
                attempt_history=attempt_history,
            ).body.decode("utf-8")
        )
    return RedirectResponse(f"/sessions/{session_id}/summary", status_code=303)
