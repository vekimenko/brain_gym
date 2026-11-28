import unittest

from fastapi.testclient import TestClient

from ui.main import app


class WebInterfaceTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_home_dashboard(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Brain Gym", response.text)
        self.assertIn("Due reviews", response.text)

    def test_resume_route(self):
        response = self.client.get("/sessions/resume")
        self.assertEqual(response.status_code, 200)

    def test_due_review_route(self):
        response = self.client.get("/sessions/review/due")
        self.assertEqual(response.status_code, 200)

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
