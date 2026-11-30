from __future__ import annotations

from typing import Any

from app.config import get_llm_model
from db.bootstrap import bootstrap
from db.repo import Repo
from services.article_loader import load_article_from_args
from services.llm_client import choose_model_for_task, generate_question_bank, judge_answer, make_client, print_score_summary
from services.dialog_service import decide_dialog_action


def run_live_mode(args: Any, repo: Repo | None = None) -> None:
    bootstrap()
    repo = repo or Repo()
    article, source_type, source_value, title = load_article_from_args(args)
    client = make_client()
    generate_model = choose_model_for_task("generate", args.model)
    grade_model = choose_model_for_task("grade", args.grade_model)

    session_id = repo.create_session(
        mode="live",
        source_type=source_type,
        source_value=source_value,
        article_text=article,
        title=title,
        config={
            "target_score": getattr(args, "target_score", 4.5),
            "max_retries": getattr(args, "max_retries", 2),
            "spaced_practice_enabled": bool(getattr(args, "spaced_practice", False)),
            "dialog_enabled": bool(getattr(args, "dialog", False)),
            "dialog_max_turns": getattr(args, "dialog_max_turns", 3),
            "dialog_min_improvement": getattr(args, "dialog_min_improvement", 0.25),
            "dialog_tone": getattr(args, "dialog_tone", "supportive"),
            "deep_discussion_enabled": bool(getattr(args, "deep_discussion", False)),
            "multi_persona_enabled": bool(getattr(args, "multi_persona", False)),
            "multi_persona_selection": getattr(args, "persona", None) or ["tutor", "peer", "challenger"],
            "multi_persona_max_turns": max(1, int(getattr(args, "persona_max_turns", 3) or 3)),
        },
    )
    print(f"Live session started (session_id={session_id}).")

    focus: list[str] = []
    target_score = float(getattr(args, "target_score", 4.5) or 4.5)
    while True:
        batch = generate_question_bank(client, generate_model, article, 1, focus if focus else None)
        if not batch:
            print("No question generated; exiting.")
            break
        question = batch[0]
        qid = repo.add_question(
            session_id,
            1,
            question.get("level", "recall"),
            question.get("question", ""),
            question.get("ideal_answer", ""),
            None,
        )
        print(f"\n[{question.get('level', 'recall').upper()}] {question['question']}")

        answer = input("Your answer > ").strip()
        if answer.strip().lower() in {"skip", "pass", "stop"}:
            repo.mark_question_status(qid, "skipped")
            print("Question skipped. Do you want to continue?")
            cont = input("Continue? [Y/n]: ").strip().lower()
            if cont in {"n", "no"}:
                break
            continue

        attempt_id = repo.add_attempt(qid, answer, 1)
        grade = judge_answer(client, grade_model, article, question["question"], question.get("ideal_answer", ""), answer)
        repo.add_grade(qid, attempt_id, grade)
        print_score_summary(grade)
        focus = list(grade.get("missed_points", []))
        history = repo.get_attempt_history(qid)
        if history:
            print("  Previous answers:")
            for attempt in history:
                score = attempt["overall_score"]
                score_text = "unscored" if score is None else f"{float(score):.1f}/5"
                print(f"  [{attempt['attempt_no']}] {score_text}: {attempt['answer_text']}")

        if getattr(args, "dialog", False):
            target_score = float(getattr(args, "target_score", 4.5) or 4.5)
            max_turns = max(1, int(getattr(args, "dialog_max_turns", 3) or 3))
            minimum_improvement = float(getattr(args, "dialog_min_improvement", 0.25) or 0.25)
            tone = getattr(args, "dialog_tone", "supportive")
            repo.add_dialog_turn(session_id, qid, "user", "answer", answer, attempt_id=attempt_id)

            action = decide_dialog_action(
                grade,
                None,
                target_score=target_score,
                minimum_improvement=minimum_improvement,
                max_turns=max_turns,
                nudge_count=0,
                hint_level=0,
                tone=tone,
            )
            if action["status"] == "completed" and action["phase"] == "completed":
                repo.upsert_dialog_state(session_id, qid, "completed", "completed", action["nudge_count"], action["hint_level"], float(grade.get("overall_score", 0) or 0), 0.0)
                repo.mark_question_status(qid, "answered")
                print(action["message"])
            else:
                repo.upsert_dialog_state(session_id, qid, action["status"], action["phase"], action["nudge_count"], action["hint_level"], float(grade.get("overall_score", 0) or 0), 0.0)
                repo.mark_question_status(qid, "active")
                repo.add_dialog_turn(session_id, qid, "coach", action["turn_type"], action["message"], action["hint_level"])
                print(f"Coach: {action['message']}")

                previous_grade = grade
                state = action
                for retry_no in range(1, max_turns + 1):
                    revised = input("Revise your answer? [answer/skip]: ").strip()
                    if revised.lower() in {"skip", "pass", "stop"}:
                        repo.upsert_dialog_state(session_id, qid, "skipped", "skipped", state["nudge_count"], state["hint_level"], float(previous_grade.get("overall_score", 0) or 0), 0.0)
                        repo.mark_question_status(qid, "skipped")
                        repo.add_dialog_turn(session_id, qid, "user", "skip", "User skipped dialog revision", state["hint_level"])
                        print("Question skipped.")
                        break

                    attempt_id = repo.add_attempt(qid, revised, retry_no + 1)
                    grade = judge_answer(client, grade_model, article, question["question"], question.get("ideal_answer", ""), revised)
                    repo.add_grade(qid, attempt_id, grade)
                    repo.add_dialog_turn(session_id, qid, "user", "answer", revised, state["hint_level"], attempt_id)
                    print_score_summary(grade)
                    focus = list(grade.get("missed_points", []))

                    state = decide_dialog_action(
                        grade,
                        previous_grade,
                        target_score=target_score,
                        minimum_improvement=minimum_improvement,
                        max_turns=max_turns,
                        nudge_count=state["nudge_count"],
                        hint_level=state["hint_level"],
                        tone=tone,
                    )
                    improvement = state.get("improvement", {}).get("score_delta", 0.0)
                    repo.upsert_dialog_state(session_id, qid, state["status"], state["phase"], state["nudge_count"], state["hint_level"], float(grade.get("overall_score", 0) or 0), float(improvement or 0.0))
                    repo.add_dialog_turn(session_id, qid, "coach", state["turn_type"], state["message"], state["hint_level"], attempt_id)
                    print(f"Coach: {state['message']}")

                    if state["status"] == "completed":
                        repo.mark_question_status(qid, "answered")
                        break
                    previous_grade = grade

            choice = input("Next question? [Y/n]: ").strip().lower()
            if choice in {"n", "no"}:
                break
            continue

        if float(grade.get("overall_score", 0) or 0) >= target_score:
            repo.mark_question_status(qid, "answered")
            print("Target score reached. Nice work.")
            choice = input("Next question? [Y/n]: ").strip().lower()
            if choice in {"n", "no"}:
                break
            continue

        retries = max(2, int(getattr(args, "max_retries", 2) or 2))
        for retry_no in range(1, retries):
            choice = input("Try again with a better answer? [Y/n]: ").strip().lower()
            if choice in {"n", "no"}:
                break
            improved = input("Revised answer > ").strip()
            if improved.strip().lower() in {"skip", "pass", "stop"}:
                break
            attempt_id = repo.add_attempt(qid, improved, retry_no + 1)
            grade = judge_answer(client, grade_model, article, question["question"], question.get("ideal_answer", ""), improved)
            repo.add_grade(qid, attempt_id, grade)
            print_score_summary(grade)
            focus = list(grade.get("missed_points", []))
            if float(grade.get("overall_score", 0) or 0) >= target_score:
                repo.mark_question_status(qid, "answered")
                print("Target score reached on retry.")
                break

        cont = input("Continue to the next question? [Y/n]: ").strip().lower()
        if cont in {"n", "no"}:
            break

    print("\nLive session saved in SQLite.")
