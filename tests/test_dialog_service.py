import sqlite3
import tempfile
import unittest

from app.cli import build_parser
from db.repo import Repo
from services.dialog_service import build_coach_message, build_discussion_prompt, build_discussion_summary, calculate_improvement, decide_dialog_action, deep_discussion_enabled, is_strong_answer, moderate_persona_round, multi_persona_enabled, normalize_persona_selection


class DialogServiceTests(unittest.TestCase):
    def test_strong_answer_requires_target_and_rubric_floor(self):
        strong = {"overall_score": 4.6, "correctness": 4.5, "completeness": 4.4, "clarity": 4.2, "evidence_use": 4.0}
        weak_evidence = dict(strong, evidence_use=2.5)
        self.assertTrue(is_strong_answer(strong))
        self.assertFalse(is_strong_answer(weak_evidence))

    def test_improvement_is_not_score_only(self):
        previous = {"overall_score": 3.0, "missed_points": ["Cause", "Evidence"]}
        score_only = {"overall_score": 3.1, "missed_points": ["Cause", "Evidence"]}
        recovered = {"overall_score": 3.1, "missed_points": ["Evidence"]}
        self.assertFalse(calculate_improvement(previous, score_only)["improved"])
        self.assertTrue(calculate_improvement(previous, recovered)["improved"])

    def test_hint_escalates_when_answer_does_not_improve(self):
        previous = {"overall_score": 2.0, "correctness": 2.0, "completeness": 2.0, "clarity": 3.0, "evidence_use": 2.0, "missed_points": ["Cause"]}
        current = dict(previous)
        action = decide_dialog_action(current, previous, target_score=4.5, minimum_improvement=0.25, max_turns=4, nudge_count=1, hint_level=0)
        self.assertEqual(action["hint_level"], 1)
        self.assertEqual(action["turn_type"], "hint")

    def test_initial_nudge_leaves_room_for_revision(self):
        weak = {"overall_score": 2.0, "correctness": 2.0, "completeness": 2.0, "clarity": 3.0, "evidence_use": 2.0, "missed_points": ["Cause"]}
        action = decide_dialog_action(weak, None, max_turns=1, nudge_count=0)
        self.assertEqual(action["status"], "active")

    def test_turn_limit_stops_dialog(self):
        weak = {"overall_score": 2.0, "correctness": 2.0, "completeness": 2.0, "clarity": 3.0, "evidence_use": 2.0, "missed_points": ["Cause"]}
        action = decide_dialog_action(weak, weak, max_turns=2, nudge_count=1)
        self.assertEqual(action["status"], "completed")
        self.assertEqual(action["phase"], "turn_limit")

    def test_coach_message_is_grounded_in_missed_point(self):
        message, turn_type = build_coach_message({"missed_points": ["Central banks raise rates"], "correctness": 2, "completeness": 2, "clarity": 3, "evidence_use": 2})
        self.assertIn("Central banks raise rates", message)
        self.assertEqual(turn_type, "nudge")

    def test_parser_accepts_dialog_options(self):
        args = build_parser().parse_args(["--mode", "live", "--text", "Article", "--dialog", "--dialog-max-turns", "5", "--dialog-min-improvement", "0.4", "--dialog-tone", "direct", "--deep-discussion", "--multi-persona", "--persona", "tutor", "--persona", "challenger", "--persona-max-turns", "2"])
        self.assertTrue(args.dialog)
        self.assertEqual(args.dialog_max_turns, 5)
        self.assertEqual(args.dialog_min_improvement, 0.4)
        self.assertEqual(args.dialog_tone, "direct")
        self.assertTrue(args.deep_discussion)
        self.assertTrue(args.multi_persona)
        self.assertEqual(args.persona, ["tutor", "challenger"])
        self.assertEqual(args.persona_max_turns, 2)

    def test_deep_discussion_feature_flag_and_source_grounding(self):
        self.assertTrue(deep_discussion_enabled({"deep_discussion_enabled": True}))
        self.assertFalse(deep_discussion_enabled({"deep_discussion_enabled": False}))
        prompt = build_discussion_prompt(
            {"question_text": "Why did rates rise?"},
            {"missed_points": ["Central bank policy"]},
        )
        self.assertIn("article", prompt)
        self.assertIn("Central bank policy", prompt)
        summary = build_discussion_summary({"question_text": "Why did rates rise?"}, "Higher rates reduce demand")
        self.assertIn("Higher rates reduce demand", summary)

    def test_multi_persona_feature_flag_and_moderator_round(self):
        self.assertTrue(multi_persona_enabled({"multi_persona_enabled": True}))
        self.assertFalse(multi_persona_enabled({"multi_persona_enabled": False}))
        self.assertEqual(normalize_persona_selection(["challenger", "unknown", "tutor", "tutor"]), ["tutor", "challenger"])
        turns = moderate_persona_round(
            {"question_text": "Why did rates rise?"},
            {"missed_points": ["Central bank policy"]},
            ["tutor", "peer", "challenger"],
        )
        self.assertEqual([turn["persona"] for turn in turns], ["tutor", "peer", "challenger"])
        self.assertTrue(all("Central bank policy" in turn["content"] or turn["persona"] == "peer" for turn in turns))


class DialogRepoTests(unittest.TestCase):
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
            CREATE TABLE dialog_state (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER NOT NULL, question_id INTEGER NOT NULL, status TEXT NOT NULL, phase TEXT NOT NULL, nudge_count INTEGER NOT NULL, hint_level INTEGER NOT NULL, last_score REAL, last_improvement REAL, updated_at TEXT NOT NULL);
            CREATE TABLE dialog_turns (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER NOT NULL, question_id INTEGER NOT NULL, attempt_id INTEGER, role TEXT NOT NULL, turn_type TEXT NOT NULL, content TEXT NOT NULL, hint_level INTEGER NOT NULL, created_at TEXT NOT NULL);
        """)
        conn.execute("INSERT INTO sessions VALUES (1, 'live', 'text', NULL, 'Article', 'Test', 'active', '2026-01-01', '2026-01-01', '{}')")
        conn.execute("INSERT INTO questions VALUES (1, 1, 1, 'recall', 'Question?', 'Answer', '[]', '', 'pending', '2026-01-01', '2026-01-01')")
        conn.commit()
        conn.close()
        self.repo = Repo(self.db_path)

    def test_dialog_state_and_turn_history_persist(self):
        self.repo.upsert_dialog_state(1, 1, "active", "nudge", 1, 0, 2.5, 0.0)
        attempt_id = self.repo.add_attempt(1, "Revised answer", 2)
        turn_id = self.repo.add_dialog_turn(1, 1, "user", "answer", "Revised answer", 0, attempt_id)
        self.repo.add_dialog_turn(1, 1, "coach", "hint", "Add the cause", 1)
        state = self.repo.get_dialog_state(1, 1)
        turns = self.repo.get_dialog_turns(1, 1)
        self.assertEqual(state["status"], "active")
        self.assertEqual(state["nudge_count"], 1)
        self.assertGreater(turn_id, 0)
        self.assertEqual(len(turns), 2)


if __name__ == "__main__":
    unittest.main()
