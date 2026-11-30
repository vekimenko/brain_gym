from __future__ import annotations

import json
from typing import Any

from db.bootstrap import bootstrap
from db.repo import Repo
from services.llm_client import choose_model_for_task, generate_question_bank, judge_answer, make_client, print_score_summary
from services.offline_grader import grade_answer_local
from services.offline_question_generator import generate_review_questions_offline


def _extract_key_points(question: dict[str, Any]) -> list[str]:
    raw_points = question.get("key_points") or []
    if isinstance(raw_points, str):
        try:
            raw_points = json.loads(raw_points)
        except json.JSONDecodeError:
            raw_points = [raw_points]
    if not isinstance(raw_points, list):
        raw_points = [str(raw_points)]
    return [str(point).strip() for point in raw_points if str(point).strip()]


def run_review_mode(args: Any, repo: Repo | None = None) -> None:
    bootstrap()
    repo = repo or Repo()

    session_id = getattr(args, "session_id", None) or getattr(args, "resume_session_id", None)
    due_only = bool(getattr(args, "due_only", False))

    if due_only:
        queue = repo.get_due_review_queue(int(session_id) if session_id is not None else None, limit=12)
        if not queue:
            print("No weak points are due for review.")
            return
        session_id = int(queue[0]["session_id"])
        session = repo.get_session_by_id(session_id)
        if session is None:
            raise ValueError(f"No session found for id={session_id}")
        weak_points = [str(row["concept_key"]) for row in queue if row["concept_key"]]
    else:
        if session_id is not None:
            session = repo.get_session_by_id(int(session_id))
            if session is None:
                raise ValueError(f"No session found for id={session_id}")
        else:
            session = repo.get_latest_session_with_grades()
            if session is None:
                raise ValueError("No graded session is available to review.")
            session_id = int(session["id"])

        weak_points = repo.get_session_weak_points(int(session_id), limit=12)
        if not weak_points:
            queue = repo.get_review_queue(int(session_id), limit=12)
            weak_points = [str(row["concept_key"]) for row in queue if row["concept_key"]]
    if not weak_points:
        print("No missed points are available for review.")
        return

    article = str(session["article_text"])
    offline_generation = bool(getattr(args, "offline_grading", False))
    client = make_client() if not offline_generation else None
    generate_model = choose_model_for_task("generate", getattr(args, "model", None)) if not offline_generation else None
    grade_model = choose_model_for_task("grade", getattr(args, "grade_model", None))
    count = max(1, int(getattr(args, "questions", 5) or 5))

    review_session_id = repo.create_session(
        mode="review",
        source_type=session["source_type"],
        source_value=session["source_value"],
        article_text=article,
        title=f"Review: {session['title'] or 'active reading session'}",
        config={"source_session_id": int(session_id), "weak_points": weak_points, "offline_grading": bool(getattr(args, "offline_grading", False))},
    )
    print(f"Review session started (session_id={review_session_id}) for: {', '.join(weak_points[:5])}")

    if offline_generation:
        batch = generate_review_questions_offline(article, count, weak_points)
    else:
        batch = generate_question_bank(client, generate_model, article, count, weak_points)
    for index, question in enumerate(batch, start=1):
        qid = repo.add_question(
            review_session_id,
            index,
            question.get("level", "recall"),
            question.get("question", ""),
            question.get("ideal_answer", ""),
            None,
            _extract_key_points(question),
        )
        print(f"\n[{question.get('level', 'recall').upper()}] {question['question']}")
        answer = input("Your answer > ").strip()
        if not answer or answer.lower() in {"skip", "pass", "stop"}:
            repo.mark_question_status(qid, "skipped")
            print("Question skipped.")
            continue
        attempt_id = repo.add_attempt(qid, answer, 1)
        if bool(getattr(args, "offline_grading", False)):
            grade = grade_answer_local(
                question.get("question", ""),
                question.get("ideal_answer", ""),
                answer,
                _extract_key_points(question),
            )
        else:
            grade = judge_answer(client, grade_model, article, question["question"], question.get("ideal_answer", ""), answer)
        repo.add_grade(qid, attempt_id, grade)
        repo.mark_question_status(qid, "answered")
        print_score_summary(grade)

    print("\nReview session complete. Weak-point progress was saved in SQLite.")
