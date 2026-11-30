from __future__ import annotations

import re
from typing import Iterable


def _sentences(article: str) -> list[str]:
    text = re.sub(r"\s+", " ", (article or "")).strip()
    if not text:
        return []
    parts = re.split(r"(?<=[.!?])\s+", text)
    return [part.strip() for part in parts if len(part.strip()) >= 20]


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", (text or "").lower()))


def _closest_sentence(article_sentences: list[str], point: str) -> str:
    point_words = _words(point)
    if not point_words:
        return point
    best = article_sentences[0] if article_sentences else point
    best_score = -1.0
    for sentence in article_sentences:
        sentence_words = _words(sentence)
        if not sentence_words:
            continue
        overlap = len(point_words & sentence_words) / max(len(point_words), 1)
        if overlap > best_score:
            best_score = overlap
            best = sentence
    return best


def generate_review_questions_offline(article: str, count: int, weak_points: Iterable[str]) -> list[dict]:
    """Create an extractive review bank without calling an LLM or network service."""
    article_sentences = _sentences(article)
    points = list(dict.fromkeys(str(point).strip() for point in weak_points if str(point).strip()))
    questions: list[dict] = []

    if points:
        for point in points:
            ideal_answer = _closest_sentence(article_sentences, point) if article_sentences else point
            questions.append({
                "level": "recall",
                "question": f"Explain this key point: {point}",
                "ideal_answer": ideal_answer,
                "key_points": [point, ideal_answer] if ideal_answer != point else [point],
            })

    for sentence in article_sentences:
        if len(questions) >= max(1, count):
            break
        core = sentence.rstrip(".!?")
        if len(core) < 20:
            continue
        questions.append({
            "level": "comprehension",
            "question": f"In your own words, explain: {core}",
            "ideal_answer": sentence,
            "key_points": [core],
        })

    return questions[:max(1, count)]
