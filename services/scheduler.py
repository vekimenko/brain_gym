from __future__ import annotations

from datetime import datetime, timedelta


REVIEW_INTERVAL_DAYS = [1, 3, 7, 14, 30]


def next_review_at(review_count: int, overall_score: float, now: datetime | None = None) -> datetime:
    now = now or datetime.now()
    if overall_score < 3.0:
        interval = REVIEW_INTERVAL_DAYS[0]
    else:
        stage = min(review_count, len(REVIEW_INTERVAL_DAYS) - 1)
        interval = REVIEW_INTERVAL_DAYS[stage]
    return now + timedelta(days=interval)


def is_due(due_at: str | None, now: datetime | None = None) -> bool:
    if not due_at:
        return True
    try:
        due = datetime.strptime(due_at, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return True
    return due <= (now or datetime.now())


def priority_for_schedule(overall_score: float, review_count: int) -> float:
    return max(0.0, 5.0 - overall_score) * 2.0 + review_count
