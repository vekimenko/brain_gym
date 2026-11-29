from __future__ import annotations

import json
import os
from typing import Any, Iterable


DIALOG_HINT_LEVELS = ("nudge", "hint", "guided_clue")


def _missed_points(grade: dict[str, Any] | None) -> set[str]:
    if not grade:
        return set()
    raw = grade.get("missed_points", []) or []
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            raw = [raw]
    return {str(point).strip().lower() for point in raw if str(point).strip()}


def is_strong_answer(grade: dict[str, Any], target_score: float = 4.5) -> bool:
    overall = float(grade.get("overall_score", 0) or 0)
    weakest = min(
        float(grade.get(name, 0) or 0)
        for name in ("correctness", "completeness", "clarity", "evidence_use")
    )
    return overall >= target_score and weakest >= max(3.5, target_score - 1.0)


def calculate_improvement(previous: dict[str, Any] | None, current: dict[str, Any]) -> dict[str, float | bool]:
    if not previous:
        return {"score_delta": 0.0, "missed_points_recovered": 0.0, "improved": False}

    previous_score = float(previous.get("overall_score", 0) or 0)
    current_score = float(current.get("overall_score", 0) or 0)
    previous_misses = _missed_points(previous)
    current_misses = _missed_points(current)
    recovered = len(previous_misses - current_misses)
    missed_delta = float(recovered) / max(1.0, float(len(previous_misses)))
    score_delta = current_score - previous_score
    return {
        "score_delta": score_delta,
        "missed_points_recovered": missed_delta,
        "improved": score_delta >= 0.25 or missed_delta >= 0.34,
    }


def build_coach_message(
    grade: dict[str, Any],
    hint_level: int = 0,
    tone: str = "supportive",
) -> tuple[str, str]:
    missed = grade.get("missed_points", []) or []
    if isinstance(missed, str):
        try:
            missed = json.loads(missed)
        except json.JSONDecodeError:
            missed = [missed]

    weakest = min(
        (str(name), float(grade.get(name, 0) or 0))
        for name in ("correctness", "completeness", "clarity", "evidence_use")
    )
    point = str(missed[0]).strip() if missed else ""

    prefix = "Let's tighten it up." if tone == "supportive" else "Improve the answer."
    level = max(0, min(hint_level, len(DIALOG_HINT_LEVELS) - 1))

    if level == 0:
        if point:
            message = f"{prefix} Revisit this point: {point}."
        else:
            message = f"{prefix} Add a clearer link to the source and its key evidence."
    elif level == 1:
        metric = weakest[0].replace("_", " ")
        if point:
            message = f"Focus on {metric}: explain specifically how {point} connects to the question."
        else:
            message = f"Focus on {weakest[0].replace('_', ' ')} and include one concrete detail from the article."
    else:
        message = "Use this structure: state the main claim, add the missing source detail, then explain why that detail supports the claim."

    turn_type = DIALOG_HINT_LEVELS[level]
    return message, turn_type


def decide_dialog_action(
    current_grade: dict[str, Any],
    previous_grade: dict[str, Any] | None,
    *,
    target_score: float = 4.5,
    minimum_improvement: float = 0.25,
    max_turns: int = 3,
    nudge_count: int = 0,
    hint_level: int = 0,
    tone: str = "supportive",
) -> dict[str, Any]:
    if is_strong_answer(current_grade, target_score):
        return {
            "status": "completed",
            "phase": "completed",
            "hint_level": hint_level,
            "nudge_count": nudge_count,
            "remaining_turns": max(0, max_turns - nudge_count),
            "message": "Target reached. Nice work.",
            "turn_type": "completed",
        }

    improvement = calculate_improvement(previous_grade, current_grade)
    score_improved = float(improvement["score_delta"]) >= minimum_improvement
    missed_improved = float(improvement["missed_points_recovered"]) >= 0.34
    improved = bool(score_improved or missed_improved)

    next_nudge_count = nudge_count + 1
    if improved:
        next_hint_level = hint_level
    else:
        next_hint_level = min(2, hint_level + 1)

    reached_limit = nudge_count > 0 and next_nudge_count >= max_turns
    if reached_limit:
        status = "completed"
        phase = "turn_limit"
    else:
        status = "active"
        phase = "nudge" if next_hint_level == 0 else DIALOG_HINT_LEVELS[next_hint_level]

    message, turn_type = build_coach_message(current_grade, next_hint_level, tone)
    if reached_limit:
        message = "The coaching limit is reached. Review the feedback, or skip to continue when you are ready."
        turn_type = "turn_limit"

    return {
        "status": status,
        "phase": phase,
        "hint_level": next_hint_level,
        "nudge_count": next_nudge_count,
        "remaining_turns": max(0, max_turns - next_nudge_count),
        "improvement": improvement,
        "message": message,
        "turn_type": turn_type,
    }


def deep_discussion_enabled(config: dict[str, Any] | None = None) -> bool:
    if config and "deep_discussion_enabled" in config:
        return bool(config["deep_discussion_enabled"])
    return os.environ.get("DEEP_DISCUSSION_ENABLED", "").strip().lower() in {"1", "true", "yes", "on"}


def build_discussion_prompt(
    question: dict[str, Any],
    grade: dict[str, Any] | None = None,
) -> str:
    missed = (grade or {}).get("missed_points", []) or []
    if isinstance(missed, str):
        try:
            missed = json.loads(missed)
        except json.JSONDecodeError:
            missed = [missed]
    missed = [str(point).strip() for point in missed if str(point).strip()]
    if missed:
        focus = missed[0]
        return (
            f"Use a specific detail from the article to justify or challenge this answer: "
            f"{question.get('question_text', '').strip()} Pay particular attention to {focus}."
        )
    return (
        f"Use a specific detail from the article to justify or challenge this answer: "
        f"{question.get('question_text', '').strip()} What evidence would change your conclusion?"
    )


PERSONA_DEFINITIONS = {
    "tutor": {"label": "Tutor", "voice": "checks understanding and explains one missing link"},
    "peer": {"label": "Peer", "voice": "restates the idea and compares with a plausible alternative"},
    "challenger": {"label": "Challenger", "voice": "asks for the strongest evidence and a fair counterargument"},
}


def multi_persona_enabled(config: dict[str, Any] | None = None) -> bool:
    if config and "multi_persona_enabled" in config:
        return bool(config["multi_persona_enabled"])
    return os.environ.get("MULTI_PERSONA_ENABLED", "").strip().lower() in {"1", "true", "yes", "on"}


def build_persona_turn(
    persona: str,
    question: dict[str, Any],
    grade: dict[str, Any] | None = None,
    user_message: str | None = None,
) -> tuple[str, str]:
    persona = persona if persona in PERSONA_DEFINITIONS else "tutor"
    definition = PERSONA_DEFINITIONS[persona]
    missed = (grade or {}).get("missed_points", []) or []
    if isinstance(missed, str):
        try:
            missed = json.loads(missed)
        except json.JSONDecodeError:
            missed = [missed]
    focus = str(missed[0]).strip() if missed else "the central claim"
    prompt = str(question.get("question_text", "")).strip()
    clean_message = " ".join(str(user_message or "").split())

    if persona == "tutor":
        message = f"Tutor: If we use the article to answer '{prompt}', what exact detail supports or corrects your point about {focus}?"
    elif persona == "peer":
        opening = f"I hear you saying '{clean_message[:180]}'." if clean_message else "Here is my shared read."
        message = f"Peer: {opening} Could {focus} also be explained by another detail in the article?"
    else:
        message = f"Challenger: What is the strongest source-based evidence against '{focus}', and how would you answer it?"
    return message, f"persona_{persona}"


def normalize_persona_selection(personas: Iterable[str] | None) -> list[str]:
    requested = list(dict.fromkeys(str(name).strip().lower() for name in (personas or []) if str(name).strip()))
    allowed = [name for name in ("tutor", "peer", "challenger") if name in requested]
    return allowed or ["tutor", "peer", "challenger"]


def moderate_persona_round(
    question: dict[str, Any],
    grade: dict[str, Any] | None,
    personas: Iterable[str],
    user_message: str | None = None,
    max_turns: int = 3,
) -> list[dict[str, str]]:
    allowed = normalize_persona_selection(personas)
    turn_limit = max(1, int(max_turns or 1))
    turns = []
    for persona in allowed[:turn_limit]:
        content, turn_type = build_persona_turn(persona, question, grade, user_message)
        turns.append({"persona": persona, "role": persona, "turn_type": turn_type, "content": content})
    return turns


def build_discussion_summary(question: dict[str, Any], user_message: str) -> str:
    clean = " ".join(str(user_message).split())
    if not clean:
        return "Discussion ended. Return to the article and identify one claim plus the evidence supporting it."
    return (
        f"Discussion checkpoint: you considered '{clean[:240]}'. "
        f"One next step is to separate the article's central claim from the supporting evidence for: "
        f"{question.get('question_text', '').strip()}"
    )
