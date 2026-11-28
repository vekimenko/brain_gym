from __future__ import annotations

import re
from typing import Any
import warnings

warnings.simplefilter('ignore')

try:
    from sentence_transformers import SentenceTransformer, util
except ImportError:  # pragma: no cover - optional dependency
    SentenceTransformer = None  # type: ignore[assignment]
    util = None  # type: ignore[assignment]

_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "but", "by", "for", "from",
    "has", "have", "he", "her", "his", "if", "in", "into", "is", "it", "its",
    "of", "on", "or", "that", "the", "their", "there", "they", "this", "to",
    "was", "were", "will", "with", "you", "your", "we", "our", "them", "than",
    "then", "these", "those", "about", "after", "before", "because", "between",
    "over", "under", "through", "more", "most", "some", "such",
}
_MODEL = None
_NEGATION_TERMS = {
    "no", "not", "never", "neither", "nor", "without", "cannot", "can't",
    "couldn't", "doesn't", "don't", "isn't", "wasn't", "weren't", "won't",
}
_OPPOSITE_PAIRS = (
    ("increase", "decrease"), ("rise", "fall"), ("more", "less"),
    ("higher", "lower"), ("up", "down"), ("gain", "loss"),
    ("grow", "shrink"), ("expand", "contract"), ("improve", "worsen"),
    ("success", "failure"), ("positive", "negative"), ("include", "exclude"),
    ("reduce", "increase"), ("support", "oppose"),
)


def _get_model():
    global _MODEL
    if SentenceTransformer is None or util is None:
        return None
    if _MODEL is None:
        _MODEL = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
    return _MODEL


def _normalize_text(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    words = [w for w in text.split() if w and w not in _STOPWORDS and len(w) > 2]
    return " ".join(words)


def _split_key_points(ideal_answer: str, max_points: int = 8) -> list[str]:
    text = (ideal_answer or "").strip()
    if not text:
        return []
    text = re.sub(r"\s+", " ", text)
    parts = re.split(r"(?<=[.!?])\s+|;\s*|\n+", text)
    points = [p.strip() for p in parts if p.strip()]
    if len(points) <= 1:
        subparts = [p.strip() for p in re.split(r",\s*|\band\b\s+", text) if p.strip()]
        if subparts:
            points = subparts
    cleaned: list[str] = []
    for point in points:
        if len(point) < 12:
            continue
        cleaned.append(point)
        if len(cleaned) >= max_points:
            break
    if not cleaned:
        cleaned = [text]
    return cleaned[:max_points]


def _detect_contradictions(ideal_answer: str, answer: str, points: list[str]) -> list[str]:
    contradictions: list[str] = []
    answer_tokens = set(re.findall(r"[a-z0-9]+", answer.lower()))

    for point in points:
        point_text = point.lower()
        point_tokens = set(re.findall(r"[a-z0-9]+", point_text))
        point_negated = bool(answer_tokens.intersection(_NEGATION_TERMS)) and bool(point_tokens.intersection(answer_tokens))

        ideal_negated = bool(re.findall(r"\b(?:no|not|never|neither|nor|without|cannot|can't|doesn't|don't|isn't|wasn't|weren't)\b", point_text))
        answer_has_negation = bool(answer_tokens.intersection(_NEGATION_TERMS))
        if point_negated and ideal_negated != answer_has_negation:
            overlap = len(point_tokens.intersection(answer_tokens)) / max(len(point_tokens), 1)
            if overlap >= 0.25:
                contradictions.append(f"Contradicts: {point}")

        opposite_found = False
        for left, right in _OPPOSITE_PAIRS:
            if left in point_tokens and right in answer_tokens:
                opposite_found = True
            if right in point_tokens and left in answer_tokens:
                opposite_found = True
        if opposite_found:
            contradictions.append(f"Uses an opposing term: {point}")

        ideal_numbers = re.findall(r"\b\d+(?:\.\d+)?%?\b", point_text)
        answer_numbers = re.findall(r"\b\d+(?:\.\d+)?%?\b", answer.lower())
        if ideal_numbers:
            shared_context = _token_overlap_score(point, answer)
            conflicting_numbers = set(answer_numbers).difference(set(ideal_numbers))
            if shared_context >= 0.25 and conflicting_numbers:
                contradictions.append(f"Conflicts with stated fact: {point}")

    return list(dict.fromkeys(contradictions))


def _token_overlap_score(ideal: str, answer: str) -> float:
    ideal_tokens = set(_normalize_text(ideal).split())
    answer_tokens = set(_normalize_text(answer).split())
    if not ideal_tokens or not answer_tokens:
        return 0.0
    overlap = len(ideal_tokens.intersection(answer_tokens))
    return overlap / max(len(ideal_tokens), 1)


def _local_semantic_similarity(ideal: str, answer: str) -> float:
    if not ideal.strip() or not answer.strip():
        return 0.0
    model = _get_model()
    if model is None:
        return _token_overlap_score(ideal, answer)
    embeddings = model.encode([ideal, answer], normalize_embeddings=True)
    return float(util.cos_sim(embeddings[0], embeddings[1]))


def grade_answer_local(question: str, ideal_answer: str, answer: str, key_points: list[str] | None = None) -> dict[str, Any]:
    print("Grade Answer Local")
    ideal_answer = ideal_answer or ""
    answer_text = (answer or "").strip()
    if not answer_text:
        missed = _split_key_points(ideal_answer) or ([ideal_answer.strip()] if ideal_answer.strip() else [])
        return {
            "correctness": 0.0,
            "completeness": 0.0,
            "clarity": 0.0,
            "evidence_use": 0.0,
            "overall_score": 0.0,
            "missed_points": missed,
            "feedback": "No answer was provided.",
            "hint": "Try to answer the question directly from the source material.",
        }

    ideal_text = ideal_answer or ""
    points = key_points or _split_key_points(ideal_text)
    if not points:
        points = [ideal_text.strip()] if ideal_text.strip() else []

    semantic = _local_semantic_similarity(ideal_text, answer_text)
    semantic = max(0.0, min(1.0, semantic))

    if SentenceTransformer is not None and util is not None:
        model = _get_model()
        if model is not None:
            point_embeddings = model.encode(points, normalize_embeddings=True)
            answer_embedding = model.encode(answer_text, normalize_embeddings=True)
            sims = util.cos_sim(answer_embedding, point_embeddings)[0]
            scores = [float(v) for v in sims]
        else:
            scores = [_token_overlap_score(point, answer_text) for point in points]
    else:
        print("SentenceTransformer or util is not available.")
        scores = [_token_overlap_score(point, answer_text) for point in points]

    contradictions = _detect_contradictions(ideal_text, answer_text, points)
    contradiction_points = {
        point
        for point in points
        if any(strike.endswith(point) for strike in contradictions)
    }

    matched = [
        point for point, score in zip(points, scores)
        if score >= 0.55 and point not in contradiction_points
    ]
    missed = [
        point for point, score in zip(points, scores)
        if score < 0.55 or point in contradiction_points
    ]
    coverage = len(matched) / len(points) if points else 1.0
    key_term = _token_overlap_score(ideal_text, answer_text)

    contradiction_penalty = min(0.25, 0.12 * len(contradictions))
    overall = 0.55 * semantic + 0.35 * coverage + 0.10 * key_term - contradiction_penalty
    overall_5 = round(max(0.0, min(5.0, overall * 5.0)), 2)
    correctness = round(max(0.0, min(5.0, (semantic - contradiction_penalty) * 5.0)), 2)
    completeness = round(max(0.0, min(5.0, coverage * 5.0)), 2)
    answer_words = max(1, len(answer_text.split()))
    clarity = round(max(0.0, min(5.0, 2.0 + (min(answer_words, 25) / 25.0) * 3.0)), 2)

    if contradictions:
        feedback = f"Potential factual mismatch detected: {'; '.join(contradictions[:2])}"
        if missed:
            feedback += f" Missing or weak points: {'; '.join(missed[:2])}"
        hint = "Remove the conflicting statement and align the answer with the source, including required facts and numbers."
    elif missed:
        feedback = f"Your answer captures the main idea but missed key points: {'; '.join(missed[:2])}"
        hint = "Include the main facts or ideas from the ideal answer in your response."
    elif semantic >= 0.55:
        feedback = "Strong answer: the main idea and most relevant details are covered."
        hint = "You can add a little more specificity or evidence if needed."
    else:
        feedback = "Your answer is only partly aligned with the source material."
        hint = "Restate the core point more directly and include key evidence or definitions."

    return {
        "correctness": correctness,
        "completeness": completeness,
        "clarity": clarity,
        "evidence_use": round(max(0.0, min(5.0, key_term * 5.0)), 2),
        "overall_score": overall_5,
        "missed_points": list(dict.fromkeys(missed + contradictions)),
        "feedback": feedback,
        "hint": hint,
    }
