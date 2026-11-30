import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from db.repo import Repo
from services.review_service import aggregate_missed_points, normalize_missed_points, spaced_practice_enabled
from services.scheduler import next_review_at, is_due, REVIEW_INTERVAL_DAYS
from ui.services.ui_session_service import get_session_summary


class MixedModeTests(unittest.TestCase):
    def test_parser_accepts_practice_mode(self):
        from app.cli import build_parser
        args = build_parser().parse_args(["--mode", "mixed", "--text", "Article", "--practice-mode", "offline"])
        self.assertEqual(args.mode, "mixed")
        self.assertEqual(args.practice_mode, "offline")

    def test_spaced_practice_disabled_by_default(self):
        self.assertFalse(spaced_practice_enabled())
        self.assertFalse(spaced_practice_enabled({"spaced_practice_enabled": False}))
        self.assertTrue(spaced_practice_enabled({"spaced_practice_enabled": True}))


class ReviewServiceTests(unittest.TestCase):
    def test_normalizes_and_deduplicates_missed_points(self):
        result = normalize_missed_points('["Cause", "effect", "Cause"]')
        self.assertEqual(result, ["Cause", "effect"])

    def test_aggregates_by_frequency(self):
        result = aggregate_missed_points([
            '["Cause", "Evidence"]',
            '["cause", "Timeline"]',
        ])
        self.assertEqual(result[0], "Cause")


class SchedulerTests(unittest.TestCase):
    def test_next_review_uses_interval_after_success_or_failure(self):
        from datetime import datetime
        now = datetime(2026, 11, 28, 12, 0, 0)
        weak_due = next_review_at(1, 2.0, now)
        strong_due = next_review_at(2, 4.5, now)
        self.assertEqual((weak_due - now).days, REVIEW_INTERVAL_DAYS[0])
        self.assertEqual((strong_due - now).days, REVIEW_INTERVAL_DAYS[2])

    def test_is_due_handles_past_and_missing_dates(self):
        from datetime import datetime
        now = datetime(2026, 11, 28, 12, 0, 0)
        self.assertTrue(is_due("2026-11-27 12:00:00", now))
        self.assertFalse(is_due("2026-11-29 12:00:00", now))
        self.assertTrue(is_due(None, now))


class ReviewQueueRepoTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        handle.close()
        self.db_path = handle.name
        conn = sqlite3.connect(self.db_path)
        conn.executescript("""
            CREATE TABLE sessions (id INTEGER PRIMARY KEY AUTOINCREMENT, mode TEXT, source_type TEXT, source_value TEXT, article_text TEXT, title TEXT, status TEXT, created_at TEXT, updated_at TEXT, config_json TEXT);
            CREATE TABLE questions (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER, question_index INTEGER, level TEXT, question_text TEXT, ideal_answer TEXT, key_points TEXT, source_context TEXT, status TEXT, created_at TEXT, updated_at TEXT);
            CREATE TABLE attempts (id INTEGER PRIMARY KEY AUTOINCREMENT, question_id INTEGER, attempt_no INTEGER, answer_text TEXT, status TEXT, created_at TEXT);
            CREATE TABLE grades (id INTEGER PRIMARY KEY AUTOINCREMENT, question_id INTEGER, attempt_id INTEGER, correctness REAL, completeness REAL, clarity REAL, evidence_use REAL, overall_score REAL, missed_points TEXT, feedback TEXT, hint TEXT, created_at TEXT);
            CREATE TABLE review_queue (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER, question_id INTEGER, concept_key TEXT, priority_score REAL, due_at TEXT, last_reviewed_at TEXT, review_count INTEGER, mastery_score REAL, status TEXT, created_at TEXT);
        """)
        conn.execute("INSERT INTO sessions VALUES (1, 'offline', 'text', NULL, 'Article', 'Test', 'active', '2026-01-01', '2026-01-01', '{\"spaced_practice_enabled\": true}')")
        conn.execute("INSERT INTO questions VALUES (1, 1, 1, 'recall', 'Question?', 'Answer', '[]', '', 'pending', '2026-01-01', '2026-01-01')")
        conn.commit()
        conn.close()
        self.repo = Repo(self.db_path)

    def test_grade_adds_and_prioritizes_review_queue(self):
        attempt_id = self.repo.add_attempt(1, "My answer", 1)
        self.repo.add_grade(1, attempt_id, {
            "correctness": 2,
            "completeness": 2,
            "clarity": 4,
            "evidence_use": 2,
            "overall_score": 2.5,
            "missed_points": ["Cause", "Evidence"],
            "feedback": "Needs detail",
            "hint": "Name the cause",
        })
        queue = self.repo.get_review_queue(1)
        self.assertEqual(len(queue), 2)
        weak_points = self.repo.get_session_weak_points(1)
        self.assertIn("Cause", weak_points)
        conn = sqlite3.connect(self.db_path)
        conn.execute("UPDATE review_queue SET due_at = '2020-01-01 00:00:00'")
        conn.commit()
        conn.close()
        due_items = self.repo.get_due_review_queue(1)
        self.assertEqual(len(due_items), 2)
        history = self.repo.get_attempt_history(1)
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["answer_text"], "My answer")
        second_attempt = self.repo.add_attempt(1, "A revised answer")
        self.assertEqual(second_attempt > 0, True)
        revised_history = self.repo.get_attempt_history(1)
        self.assertEqual(revised_history[0]["attempt_no"], 2)
        recent = self.repo.get_recent_session_scores(limit=8)
        self.assertEqual(len(recent), 1)
        summary = get_session_summary(self.repo, 1)
        self.assertIn("rubric_averages", summary)
        self.assertIn("progress_percent", summary)
        self.assertIn("trend", summary)


if __name__ == "__main__":
    unittest.main()
