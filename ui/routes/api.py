from __future__ import annotations

from typing import Any

import json

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from db.repo import Repo
from services.dialog_service import build_discussion_prompt, build_discussion_summary, decide_dialog_action, deep_discussion_enabled, moderate_persona_round, multi_persona_enabled
from ui.services.ui_session_service import answer_question, create_session_from_form, get_session_summary

router = APIRouter(prefix="/api", tags=["api"])


def require_mutable_session(repo: Repo, session_id: int):
    session = repo.get_session_by_id(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if session["status"] == "closed":
        raise HTTPException(status_code=409, detail="Session is closed")
    return session


class CreateSessionRequest(BaseModel):
    url: str | None = None
    youtube: str | None = None
    file: str | None = None
    text: str | None = None
    questions: int = 5
    offline_grading: bool = False
    mode: str = Field(default="offline", pattern="^(live|offline|mixed|review)$")
    practice_mode: str = Field(default="offline", pattern="^(live|offline)$")
    spaced_practice: bool = False
    dialog: bool = False
    dialog_max_turns: int = 3
    dialog_min_improvement: float = 0.25
    dialog_tone: str = "supportive"
    deep_discussion: bool = False
    multi_persona: bool = False
    persona_selection: list[str] = ["tutor", "peer", "challenger"]
    persona_max_turns: int = 3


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


@router.post("/sessions/{session_id}/close")
async def close_api_session(session_id: int):
    repo = Repo()
    if repo.get_session_by_id(session_id) is None:
        raise HTTPException(status_code=404, detail="Session not found")
    repo.close_session(session_id)
    return {"status": "closed", "session_id": session_id}


@router.get("/sessions/{session_id}/summary")
async def api_session_summary(session_id: int):
    repo = Repo()
    if repo.get_session_by_id(session_id) is None:
        raise HTTPException(status_code=404, detail="Session not found")
    return get_session_summary(repo, session_id)


class AnswerRequest(BaseModel):
    answer: str


class DiscussionRequest(BaseModel):
    message: str | None = None


class PersonaRequest(BaseModel):
    message: str | None = None
    personas: list[str] = []
    max_turns: int = 0


@router.get("/sessions/{session_id}/questions/{question_id}")
async def api_question(session_id: int, question_id: int):
    repo = Repo()
    session = repo.get_session_by_id(session_id)
    question = repo.get_question_by_id(question_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if question is None or question["session_id"] != session_id:
        raise HTTPException(status_code=404, detail="Question not found")
    dialog_state = repo.get_dialog_state(session_id, question_id)
    dialog_turns = repo.get_dialog_turns(session_id, question_id)
    return {
        "session": dict(session),
        "question": dict(question),
        "attempt_history": [dict(row) for row in repo.get_attempt_history(question_id)],
        "dialog_state": dict(dialog_state) if dialog_state else None,
        "dialog_turns": [dict(row) for row in dialog_turns],
    }


@router.post("/sessions/{session_id}/questions/{question_id}/answer")
async def api_answer(session_id: int, question_id: int, payload: AnswerRequest):
    repo = Repo()
    session = repo.get_session_by_id(session_id)
    question = repo.get_question_by_id(question_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if session["status"] == "closed":
        raise HTTPException(status_code=409, detail="Session is closed")
    if question is None or question["session_id"] != session_id:
        raise HTTPException(status_code=404, detail="Question not found")

    config = {}
    try:
        config = json.loads(session["config_json"] or "{}")
    except Exception:
        pass
    offline_grading = bool(
        config.get("offline_grading", False)
        and (
            session["mode"] == "offline"
            or (
                session["mode"] == "mixed"
                and config.get("practice_mode", "offline") == "offline"
            )
        )
    )

    dialog_enabled = bool(config.get("dialog_enabled", False))
    dialog_state = repo.get_dialog_state(session_id, question_id)
    previous_grade = repo.get_question_latest_grade(question_id)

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

    dialog_payload = None
    if dialog_enabled and result["status"] == "answered":
        grade = result["grade"]
        attempt_id = result.get("attempt_id")
        repo.add_dialog_turn(session_id, question_id, "user", "answer", payload.answer, dialog_state["hint_level"] if dialog_state else 0, attempt_id)

        existing_nudges = int(dialog_state["nudge_count"] if dialog_state else 0)
        existing_hint = int(dialog_state["hint_level"] if dialog_state else 0)
        previous = dict(previous_grade) if previous_grade and dialog_state else None
        action = decide_dialog_action(
            grade,
            previous,
            target_score=float(config.get("target_score", 4.5) or 4.5),
            minimum_improvement=float(config.get("dialog_min_improvement", 0.25) or 0.25),
            max_turns=max(1, int(config.get("dialog_max_turns", 3) or 3)),
            nudge_count=existing_nudges,
            hint_level=existing_hint,
            tone=str(config.get("dialog_tone", "supportive")),
        )
        repo.upsert_dialog_state(
            session_id,
            question_id,
            action["status"],
            action["phase"],
            action["nudge_count"],
            action["hint_level"],
            float(grade.get("overall_score", 0) or 0),
            float(action.get("improvement", {}).get("score_delta", 0.0) or 0.0),
        )
        repo.add_dialog_turn(session_id, question_id, "coach", action["turn_type"], action["message"], action["hint_level"], attempt_id)

        if action["status"] == "active":
            repo.mark_question_status(question_id, "active")
        else:
            repo.mark_question_status(question_id, "answered")

        dialog_state = repo.get_dialog_state(session_id, question_id)
        dialog_payload = {
            **action,
            "state": dict(dialog_state) if dialog_state else None,
            "turns": [dict(row) for row in repo.get_dialog_turns(session_id, question_id)],
        }

    next_question = None
    if not dialog_payload or dialog_payload["status"] != "active":
        next_question = repo.get_first_pending_question(session_id)

    return {
        **result,
        "attempt_history": [dict(row) for row in repo.get_attempt_history(question_id)],
        "next_question_id": next_question["id"] if next_question else None,
        "dialog": dialog_payload,
        "dialog_state": dict(repo.get_dialog_state(session_id, question_id)) if repo.get_dialog_state(session_id, question_id) else None,
        "dialog_turns": [dict(row) for row in repo.get_dialog_turns(session_id, question_id)],
    }


@router.post("/sessions/{session_id}/questions/{question_id}/dialog/skip")
async def api_skip_dialog(session_id: int, question_id: int):
    repo = Repo()
    require_mutable_session(repo, session_id)
    question = repo.get_question_by_id(question_id)
    if question is None or question["session_id"] != session_id:
        raise HTTPException(status_code=404, detail="Question not found")

    state = repo.get_dialog_state(session_id, question_id)
    nudge_count = int(state["nudge_count"] if state else 0)
    hint_level = int(state["hint_level"] if state else 0)
    last_score = float(state["last_score"] if state and state["last_score"] is not None else 0)
    repo.upsert_dialog_state(session_id, question_id, "skipped", "skipped", nudge_count, hint_level, last_score, 0.0)
    repo.mark_question_status(question_id, "skipped")
    repo.add_dialog_turn(session_id, question_id, "user", "skip", "User skipped dialog revision", hint_level)

    next_question = repo.get_first_pending_question(session_id)
    return {
        "status": "skipped",
        "phase": "skipped",
        "next_question_id": next_question["id"] if next_question else None,
        "dialog_state": dict(repo.get_dialog_state(session_id, question_id)),
        "dialog_turns": [dict(row) for row in repo.get_dialog_turns(session_id, question_id)],
    }


@router.post("/sessions/{session_id}/questions/{question_id}/dialog/discuss")
async def api_deep_discussion(session_id: int, question_id: int, payload: DiscussionRequest):
    repo = Repo()
    session = require_mutable_session(repo, session_id)
    question = repo.get_question_by_id(question_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if question is None or question["session_id"] != session_id:
        raise HTTPException(status_code=404, detail="Question not found")

    try:
        config = json.loads(session["config_json"] or "{}")
    except Exception:
        config = {}
    if not deep_discussion_enabled(config):
        raise HTTPException(status_code=403, detail="Deep discussion is not enabled")

    state = repo.get_dialog_state(session_id, question_id)
    if state is None or state["status"] not in {"completed", "skipped"}:
        raise HTTPException(status_code=409, detail="Complete or skip the coaching loop before deep discussion")

    hint_level = int(state["hint_level"] if state else 0)
    if payload.message:
        repo.add_dialog_turn(session_id, question_id, "user", "discussion", payload.message.strip(), hint_level)

    grade = repo.get_question_latest_grade(question_id)
    grade_dict = dict(grade) if grade else None
    if payload.message:
        message = build_discussion_summary(dict(question), payload.message)
        turn_type = "discussion_summary"
    else:
        message = build_discussion_prompt(dict(question), grade_dict)
        turn_type = "discussion"
    repo.add_dialog_turn(session_id, question_id, "coach", turn_type, message, hint_level)

    return {
        "status": "active",
        "phase": "discussion",
        "message": message,
        "turn_type": turn_type,
        "dialog_state": dict(repo.get_dialog_state(session_id, question_id)),
        "dialog_turns": [dict(row) for row in repo.get_dialog_turns(session_id, question_id)],
    }


@router.post("/sessions/{session_id}/questions/{question_id}/dialog/personas")
async def api_multi_persona_discussion(session_id: int, question_id: int, payload: PersonaRequest):
    repo = Repo()
    session = require_mutable_session(repo, session_id)
    question = repo.get_question_by_id(question_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    if question is None or question["session_id"] != session_id:
        raise HTTPException(status_code=404, detail="Question not found")

    try:
        config = json.loads(session["config_json"] or "{}")
    except Exception:
        config = {}
    if not multi_persona_enabled(config):
        raise HTTPException(status_code=403, detail="Multi-persona discussion is not enabled")

    state = repo.get_dialog_state(session_id, question_id)
    if state is None or state["status"] not in {"completed", "skipped"}:
        raise HTTPException(status_code=409, detail="Complete or skip the coaching loop before persona discussion")

    hint_level = int(state["hint_level"] if state else 0)
    if payload.message:
        repo.add_dialog_turn(session_id, question_id, "user", "persona_user", payload.message.strip(), hint_level)

    grade = repo.get_question_latest_grade(question_id)
    grade_dict = dict(grade) if grade else None
    selected_personas = payload.personas or config.get("multi_persona_selection") or ["tutor", "peer", "challenger"]
    max_turns = payload.max_turns if payload.max_turns > 0 else int(config.get("multi_persona_max_turns", 3) or 3)
    persona_turns = moderate_persona_round(
        dict(question),
        grade_dict,
        selected_personas,
        payload.message,
        max_turns=max_turns,
    )
    for persona_turn in persona_turns:
        repo.add_dialog_turn(
            session_id,
            question_id,
            persona_turn["role"],
            persona_turn["turn_type"],
            persona_turn["content"],
            hint_level,
        )

    latest = persona_turns[-1]
    repo.upsert_dialog_state(session_id, question_id, "active", "persona_discussion", int(state["nudge_count"]), hint_level, float(state["last_score"] or 0), float(state["last_improvement"] or 0))
    return {
        "status": "active",
        "phase": "persona_discussion",
        "message": latest["content"],
        "turn_type": latest["turn_type"],
        "dialog_state": dict(repo.get_dialog_state(session_id, question_id)),
        "dialog_turns": [dict(row) for row in repo.get_dialog_turns(session_id, question_id)],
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
            "status": "closed" if row["status"] == "closed" else ("complete" if total and answered == total else "in_progress"),
            "pending_count": total - answered,
            "answered_count": answered,
            "continue_question_id": (pending["id"] if pending else None) if row["status"] != "closed" else None,
        })
    return {"sessions": sessions}


@router.get("/review/due")
async def api_due_reviews():
    repo = Repo()
    return {"due_items": [dict(row) for row in repo.get_due_review_queue(limit=100)]}


class CreateDueReviewRequest(BaseModel):
    questions: int = 5
    offline_grading: bool = False
    mode: str = Field(default="offline", pattern="^(live|offline)$")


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
        if payload.mode == "offline":
            from services.offline_question_generator import generate_review_questions_offline
            offline_grading = True
            batch = generate_review_questions_offline(source_session["article_text"], payload.questions, weak_points)
        else:
            offline_grading = payload.offline_grading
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
        config={"source_session_id": int(source_session["id"]), "weak_points": weak_points, "offline_grading": offline_grading, "offline_generation": payload.mode == "offline", "review_mode": payload.mode},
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
