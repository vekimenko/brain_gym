from __future__ import annotations

import json
from typing import Any

from db.repo import Repo
from services.article_loader import load_article_from_args
from services.llm_client import choose_model_for_task, generate_question_bank, judge_answer, make_client
from services.offline_grader import grade_answer_local
from services.offline_question_generator import generate_review_questions_offline


def _form_args_to_obj(form: dict[str, Any]):
    return type("Args", (), form)()


def create_session_from_form(repo: Repo, form: dict[str, Any], offline_grading: bool = False) -> dict[str, Any]:
    mode = str(form.get("mode") or "offline")
    practice_mode = str(form.get("practice_mode") or "offline")
    if mode not in {"live", "offline", "mixed", "review"}:
        raise ValueError("Mode must be live, offline, mixed, or review")
    if practice_mode not in {"live", "offline"}:
        raise ValueError("Mixed practice mode must be live or offline")

    article, source_type, source_value, title = load_article_from_args(_form_args_to_obj(form))
    client = None
    generate_model = None
    if mode != "offline":
        client = make_client()
        generate_model = choose_model_for_task("generate", form.get("model"))
    session_id = repo.create_session(
        mode=mode,
        source_type=source_type,
        source_value=source_value,
        article_text=article,
        title=title,
        config={
            "questions": form.get("questions", 5),
            "offline_grading": offline_grading,
            "practice_mode": practice_mode,
            "spaced_practice_enabled": bool(form.get("spaced_practice", False)),
            "dialog_enabled": bool(form.get("dialog", False)),
            "dialog_max_turns": max(1, int(form.get("dialog_max_turns", 3) or 3)),
            "dialog_min_improvement": float(form.get("dialog_min_improvement", 0.25) or 0.25),
            "dialog_tone": form.get("dialog_tone", "supportive"),
            "deep_discussion_enabled": bool(form.get("deep_discussion", False)),
            "multi_persona_enabled": bool(form.get("multi_persona", False)),
            "multi_persona_selection": form.get("persona_selection") or ["tutor", "peer", "challenger"],
            "multi_persona_max_turns": max(1, int(form.get("persona_max_turns", 3) or 3)),
        },
    )
    count = int(form.get("questions", 5) or 5)
    if mode == "offline":
        batch = generate_review_questions_offline(article, count, [])
    else:
        batch = generate_question_bank(client, generate_model, article, count, [])
    for index, question in enumerate(batch, start=1):
        repo.add_question(
            session_id,
            index,
            question.get("level", "recall"),
            question.get("question", ""),
            question.get("ideal_answer", ""),
            None,
            question.get("key_points") or [],
        )
    return {"session_id": session_id, "title": title, "article": article, "question_count": len(batch)}


def get_session_summary(repo: Repo, session_id: int) -> dict[str, Any]:
    session = repo.get_session_by_id(session_id)
    questions = repo.list_session_questions(session_id)
    answered = [q for q in questions if q["status"] == "answered"]
    grade_rows = []
    for q in answered:
        grade = repo.get_question_latest_grade(q["id"])
        if grade is not None:
            grade_rows.append({
                "question_id": q["id"],
                "question_text": q["question_text"],
                "level": q["level"],
                "overall_score": grade["overall_score"],
                "correctness": grade["correctness"],
                "completeness": grade["completeness"],
                "clarity": grade["clarity"],
                "evidence_use": grade["evidence_use"],
                "feedback": grade["feedback"],
                "missed_points": json.loads(grade["missed_points"] or "[]"),
            })
    avg_score = 0.0
    if grade_rows:
        avg_score = sum(float(item["overall_score"] or 0) for item in grade_rows) / len(grade_rows)
    weak_points: list[str] = []
    for item in grade_rows:
        weak_points.extend(item["missed_points"])

    rubric_averages = {
        metric: round(sum(float(item[metric] or 0) for item in grade_rows) / len(grade_rows), 2)
        if grade_rows else 0.0
        for metric in ("correctness", "completeness", "clarity", "evidence_use")
    }
    unique_weak_points = list(dict.fromkeys(weak_points))
    strong_count = sum(1 for item in grade_rows if float(item["overall_score"] or 0) >= 4.0)
    progress_percent = round((len(answered) / len(questions) * 100) if questions else 0, 0)
    trend = repo.get_recent_session_scores(limit=8)

    return {
        "session": session,
        "questions": questions,
        "pending_count": sum(1 for q in questions if q["status"] == "pending"),
        "completed_count": sum(1 for q in questions if q["status"] == "answered"),
        "answer_count": len(questions),
        "average_score": round(avg_score, 2),
        "grades": grade_rows,
        "weak_points": unique_weak_points[:10],
        "rubric_averages": rubric_averages,
        "strong_count": strong_count,
        "progress_percent": progress_percent,
        "trend": trend,
        "review_ready": len(grade_rows) > 0,
    }


def answer_question(repo: Repo, question_id: int, answer_text: str, offline_grading: bool = False, article: str | None = None) -> dict[str, Any]:
    question = repo.get_question_by_id(question_id)
    if question is None:
        raise ValueError("Question not found")
    answer = (answer_text or "").strip()
    if not answer:
        repo.mark_question_status(question_id, "skipped")
        return {"status": "skipped", "message": "Empty answer stored as skipped."}
    attempt_id = repo.add_attempt(question_id, answer)
    ideal_answer = question["ideal_answer"] or ""
    if offline_grading:
        raw_points = question["key_points"] or "[]"
        try:
            key_points = json.loads(raw_points)
        except json.JSONDecodeError:
            key_points = []
        grade = grade_answer_local(question["question_text"], ideal_answer, answer, key_points)
    else:
        client = make_client()
        grade_model = choose_model_for_task("grade", None)
        article_text = article or repo.get_session_by_id(question["session_id"])["article_text"]
        grade = judge_answer(client, grade_model, article_text, question["question_text"], ideal_answer, answer)
    repo.add_grade(question_id, attempt_id, grade)
    repo.mark_question_status(question_id, "answered")
    return {"status": "answered", "grade": grade, "attempt_id": attempt_id}
