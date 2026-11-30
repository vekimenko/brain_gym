import os
import unittest

from fastapi.testclient import TestClient

from ui.main import app


class WebInterfaceTests(unittest.TestCase):
    def test_root_dotenv_is_loaded(self):
        from app.config import load_env
        os.environ.pop("LLM_API_KEY", None)
        os.environ.pop("OPENAI_API_KEY", None)
        load_env()
        self.assertTrue(os.environ.get("LLM_API_KEY") or os.environ.get("OPENAI_API_KEY"))

        from services.llm_client import make_client
        client = make_client()
        self.assertIsNotNone(client)

    def setUp(self):
        self.client = TestClient(app)

    def test_home_dashboard(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Brain Gym", response.text)
        self.assertIn("/assets/", response.text)

    def test_resume_route(self):
        response = self.client.get("/sessions/resume")
        self.assertEqual(response.status_code, 200)

    def test_due_review_route(self):
        response = self.client.get("/sessions/review/due")
        self.assertEqual(response.status_code, 200)

    def test_due_review_template_has_explicit_mode_buttons(self):
        import pathlib
        template = pathlib.Path("ui/templates/due_reviews.html").read_text(encoding="utf-8")
        self.assertIn("Start offline review", template)
        self.assertIn("Start online review", template)
        self.assertNotIn("<select name=\"mode\">", template)

    def test_offline_session_does_not_need_llm(self):
        from unittest.mock import patch
        from db.repo import Repo
        with patch("ui.services.ui_session_service.make_client", side_effect=AssertionError("LLM should not be used")):
            with patch("ui.services.ui_session_service.choose_model_for_task", side_effect=AssertionError("LLM should not be used")):
                from ui.services.ui_session_service import create_session_from_form
                result = create_session_from_form(
                    Repo(),
                    {"mode": "offline", "text": "Photosynthesis converts light into chemical energy. It occurs in plant chloroplasts.", "questions": 2},
                    offline_grading=True,
                )
        self.assertGreater(result["question_count"], 0)

    def test_api_answer_route_returns_grade(self):
        from db.repo import Repo
        repo = Repo()
        session_id = repo.create_session(
            mode="offline",
            source_type="text",
            source_value="test",
            article_text="Photosynthesis converts light into chemical energy.",
            title="Template smoke test",
            config={"offline_grading": True},
        )
        question_id = repo.add_question(
            session_id,
            1,
            "recall",
            "What does photosynthesis convert?",
            "Light into chemical energy.",
            None,
            ["Light is converted into chemical energy."],
        )
        response = self.client.post(
            f"/api/sessions/{session_id}/questions/{question_id}/answer",
            json={"answer": "Photosynthesis converts light into chemical energy."},
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["status"], "answered")
        self.assertIn("overall_score", body["grade"])

    def test_mixed_mode_requires_valid_practice_mode(self):
        from db.repo import Repo
        from ui.services.ui_session_service import create_session_from_form

        with self.assertRaisesRegex(ValueError, "Mixed practice mode"):
            create_session_from_form(
                Repo(),
                {"mode": "mixed", "practice_mode": "invalid", "text": "Article"},
            )

    def test_api_rejects_invalid_mode(self):
        response = self.client.post("/api/sessions", json={"mode": "invalid", "text": "Article"})
        self.assertEqual(response.status_code, 422)

    def test_close_in_progress_session(self):
        from db.repo import Repo
        repo = Repo()
        session_id = repo.create_session(
            mode="offline",
            source_type="text",
            source_value="test",
            article_text="The sky appears blue.",
            title="Close test",
        )
        response = self.client.post(f"/api/sessions/{session_id}/close")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "closed")
        self.assertEqual(repo.get_session_by_id(session_id)["status"], "closed")

        blocked = self.client.get(f"/api/sessions/{session_id}/summary")
        self.assertEqual(blocked.status_code, 200)

    def test_api_session_list(self):
        response = self.client.get("/api/sessions")
        self.assertEqual(response.status_code, 200)
        self.assertIn("sessions", response.json())

    def test_api_due_reviews(self):
        response = self.client.get("/api/review/due")
        self.assertEqual(response.status_code, 200)
        self.assertIn("due_items", response.json())


if __name__ == "__main__":
    unittest.main()
