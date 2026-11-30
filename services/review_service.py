from __future__ import annotations

import json
import os
from collections import Counter
from typing import Iterable


def normalize_missed_points(raw_points: Iterable[str] | str | None) -> list[str]:
    if not raw_points:
        return []
    if isinstance(raw_points, str):
        try:
            parsed = json.loads(raw_points)
        except json.JSONDecodeError:
            parsed = [raw_points]
        raw_points = parsed if isinstance(parsed, list) else [str(parsed)]

    normalized: list[str] = []
    seen: set[str] = set()
    for raw_point in raw_points:
        point = str(raw_point).strip()
        key = point.casefold()
        if point and key not in seen:
            seen.add(key)
            normalized.append(point)
    return normalized


def aggregate_missed_points(raw_grade_points: Iterable[str], limit: int = 12) -> list[str]:
    counts: Counter[str] = Counter()
    display_names: dict[str, str] = {}
    for raw_points in raw_grade_points:
        for point in normalize_missed_points(raw_points):
            key = point.casefold()
            counts[key] += 1
            display_names.setdefault(key, point)
    ranked = sorted(counts.items(), key=lambda item: (-item[1], display_names[item[0]].casefold()))
    return [display_names[key] for key, _ in ranked[:limit]]


def prioritize_review_queue(items: list[dict], limit: int = 10) -> list[dict]:
    return sorted(items, key=lambda item: (-float(item.get("priority_score", 0) or 0), str(item.get("concept_key", ""))))[:limit]


def spaced_practice_enabled(config: dict | None = None) -> bool:
    if config and "spaced_practice_enabled" in config:
        return bool(config["spaced_practice_enabled"])
    return os.environ.get("SPACED_PRACTICE_ENABLED", "").strip().lower() in {"1", "true", "yes", "on"}
