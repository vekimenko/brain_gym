import unittest

import services.offline_grader as grader


class OfflineMismatchTests(unittest.TestCase):
    def setUp(self):
        self.original_sentence_transformer = grader.SentenceTransformer
        self.original_util = grader.util
        grader.SentenceTransformer = None
        grader.util = None

    def tearDown(self):
        grader.SentenceTransformer = self.original_sentence_transformer
        grader.util = self.original_util

    def test_negation_conflict_is_detected(self):
        point = "Interest rates rise during inflation"
        contradictions = grader._detect_contradictions(
            "Interest rates rise during inflation",
            "Interest rates do not rise during inflation",
            [point],
        )
        self.assertTrue(any("Contradicts" in item for item in contradictions))

    def test_opposing_term_is_detected(self):
        contradictions = grader._detect_contradictions(
            "Higher interest rates reduce spending",
            "Higher interest rates increase spending",
            ["Higher interest rates reduce spending"],
        )
        self.assertTrue(any("opposing term" in item for item in contradictions))

    def test_conflicting_number_is_detected(self):
        contradictions = grader._detect_contradictions(
            "The reserve target is 30 percent",
            "The reserve target is 40 percent",
            ["The reserve target is 30 percent"],
        )
        self.assertTrue(any("stated fact" in item for item in contradictions))

    def test_contradiction_reduces_score_and_is_missed(self):
        ideal = "Higher interest rates reduce spending"
        grade = grader.grade_answer_local(
            "What effect do higher interest rates have?",
            ideal,
            "Higher interest rates increase spending",
            [ideal],
        )
        self.assertLess(grade["correctness"], 4.0)
        self.assertTrue(any("opposing term" in point for point in grade["missed_points"]))


if __name__ == "__main__":
    unittest.main()
