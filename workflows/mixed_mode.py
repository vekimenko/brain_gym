from __future__ import annotations

import json
from typing import Any

from db.bootstrap import bootstrap
from db.repo import Repo
from services.article_loader import load_article_from_args
from services.llm_client import choose_model_for_task, generate_question_bank, judge_answer, make_client, print_score_summary
from workflows.offline_mode import run_offline_mode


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


def run_mixed_mode(args: Any, repo: Repo | None = None) -> None:
    bootstrap()
    repo = repo or Repo()

    article, source_type, source_value, title = load_article_from_args(args)
    client = make_client()
    generate_model = choose_model_for_task("generate", getattr(args, "model", None))
    count = max(1, int(getattr(args, "questions", 5) or 5))

    session_id = repo.create_session(
        mode="mixed",
        source_type=source_type,
        source_value=source_value,
        article_text=article,
        title=title,
        config={
            "questions": count,
            "offline_grading": bool(getattr(args, "offline_grading", False)),
            "spaced_practice_enabled": bool(getattr(args, "spaced_practice", False)),
        },
    )

    batch = generate_question_bank(client, generate_model, article, count, None)
    for index, question in enumerate(batch, start=1):
        repo.add_question(
            session_id,
            index,
            question.get("level", "recall"),
            question.get("question", ""),
            question.get("ideal_answer", ""),
            None,
            _extract_key_points(question),
        )

    print(f"Mixed session created (session_id={session_id}) with {len(batch)} question(s).")
    practice_mode = getattr(args, "practice_mode", None)
    if practice_mode not in {"live", "offline"}:
        response = input("Practice now with live or offline mode? [live/offline]: ").strip().lower()
        practice_mode = "live" if response == "live" else "offline"

    if practice_mode == "offline":
        args.resume_session_id = session_id
        args.session_id = None
        run_offline_mode(args, repo=repo)
    else:
        grade_model = choose_model_for_task("grade", getattr(args, "grade_model", None))
        target_score = float(getattr(args, "target_score", 4.5) or 4.5)
        max_retries = max(1, int(getattr(args, "max_retries", 3) or 3))

        for row in repo.list_pending_questions(session_id):
            print(f"\n[{row['level'].upper()}] {row['question_text']}")
            history = repo.get_attempt_history(row["id"])
            if history:
                print("Previous answers:")
                for attempt in history:
                    score = attempt["overall_score"]
                    score_text = "unscored" if score is None else f"{float(score):.1f}/5"
                    print(f"  [{attempt['attempt_no']}] {score_text}: {attempt['answer_text']}")

            answer = input("Your answer > ").strip()
            if not answer or answer.lower() in {"skip", "pass", "stop"}:
                repo.mark_question_status(row["id"], "skipped")
                continue

            attempt_no = 1
            attempt_id = repo.add_attempt(row["id"], answer, attempt_no)
            grade = judge_answer(client, grade_model, article, row["question_text"], row["ideal_answer"] or "", answer)
            repo.add_grade(row["id"], attempt_id, grade)
            print_score_summary(grade)

            while float(grade.get("overall_score", 0) or 0) < target_score and attempt_no < max_retries:
                choice = input("Try again with a better answer? [Y/n]: ").strip().lower()
                if choice in {"n", "no"}:
                    break
                revised = input("Revised answer > ").strip()
                if not revised or revised.lower() in {"skip", "pass", "stop"}:
                    break
                attempt_no += 1
                attempt_id = repo.add_attempt(row["id"], revised, attempt_no)
                grade = judge_answer(client, grade_model, article, row["question_text"], row["ideal_answer"] or "", revised)
                repo.add_grade(row["id"], attempt_id, grade)
                print_score_summary(grade)

            repo.mark_question_status(row["id"], "answered")

        print("\nMixed live practice complete. Progress was saved in SQLite.")
