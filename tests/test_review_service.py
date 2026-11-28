import sqlite3
import tempfile
import unittest

from db.repo import Repo
from services.review_service import aggregate_missed_points, normalize_missed_points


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
        conn.execute("INSERT INTO sessions VALUES (1, 'offline', 'text', NULL, 'Article', 'Test', 'active', '2026-01-01', '2026-01-01', '{}')")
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


if __name__ == "__main__":
    unittest.main()
