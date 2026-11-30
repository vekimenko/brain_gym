from __future__ import annotations

import json
import sqlite3
from difflib import SequenceMatcher
from typing import Any

from app.config import get_db_path
from services.review_service import aggregate_missed_points, spaced_practice_enabled
from services.scheduler import next_review_at, is_due, priority_for_schedule


class Repo:
    def __init__(self, db_path: str | None = None):
        self.db_path = db_path or get_db_path()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def create_session(self, mode: str, source_type: str, source_value: str, article_text: str, title: str | None = None, config: dict[str, Any] | None = None) -> int:
        conn = self.connect()
        now = __import__("time").strftime("%Y-%m-%d %H:%M:%S")
        row = conn.execute(
            """
            INSERT INTO sessions (mode, source_type, source_value, article_text, title, status, created_at, updated_at, config_json)
            VALUES (?, ?, ?, ?, ?, 'active', ?, ?, ?)
            """,
            (mode, source_type, source_value, article_text, title, now, now, json.dumps(config or {}, ensure_ascii=False)),
        )
        conn.commit()
        session_id = row.lastrowid
        conn.close()
        return session_id

    def add_question(self, session_id: int, question_index: int, level: str, question_text: str, ideal_answer: str | None = None, source_context: str | None = None, key_points: list[str] | None = None, source_question_id: int | None = None) -> int:
        conn = self.connect()
        now = __import__("time").strftime("%Y-%m-%d %H:%M:%S")

        if source_question_id is None:
            session = conn.execute("SELECT mode, source_type, source_value FROM sessions WHERE id = ?", (session_id,)).fetchone()
            if session and session["mode"] == "review":
                source_question_id = self._find_source_question_id(conn, session_id, question_text)

        row = conn.execute(
            """
            INSERT INTO questions (session_id, question_index, level, question_text, ideal_answer, key_points, source_context, source_question_id, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)
            """,
            (session_id, question_index, level, question_text, ideal_answer or "", json.dumps(key_points or [], ensure_ascii=False), source_context or "", source_question_id, now, now),
        )
        conn.commit()
        qid = row.lastrowid
        conn.close()
        return qid

    def list_pending_questions(self, session_id: int):
        conn = self.connect()
        rows = conn.execute(
            "SELECT * FROM questions WHERE session_id = ? AND status = 'pending' ORDER BY question_index ASC",
            (session_id,),
        ).fetchall()
        conn.close()
        return rows

    def list_session_questions(self, session_id: int, status: str | None = None):
        conn = self.connect()
        query = "SELECT * FROM questions WHERE session_id = ?"
        params: list[Any] = [session_id]
        if status:
            query += " AND status = ?"
            params.append(status)
        query += " ORDER BY question_index ASC"
        rows = conn.execute(query, tuple(params)).fetchall()
        conn.close()
        return rows

    def mark_question_status(self, question_id: int, status: str) -> None:
        conn = self.connect()
        conn.execute(
            "UPDATE questions SET status = ?, updated_at = ? WHERE id = ?",
            (status, __import__("time").strftime("%Y-%m-%d %H:%M:%S"), question_id),
        )
        conn.commit()
        conn.close()

    def add_attempt(self, question_id: int, answer_text: str, attempt_no: int | None = None) -> int:
        conn = self.connect()
        now = __import__("time").strftime("%Y-%m-%d %H:%M:%S")
        if attempt_no is None:
            question_ids = {question_id}
            question_columns = {row["name"] for row in conn.execute("PRAGMA table_info(questions)").fetchall()}
            source_select = ", source_question_id" if "source_question_id" in question_columns else ""
            question = conn.execute(f"SELECT session_id, question_text{source_select} FROM questions WHERE id = ?", (question_id,)).fetchone()
            if question:
                if "source_question_id" in question.keys() and question["source_question_id"]:
                    question_ids.add(int(question["source_question_id"]))
                session = conn.execute("SELECT mode FROM sessions WHERE id = ?", (int(question["session_id"]),)).fetchone()
                if session and session["mode"] == "review":
                    for matched_id in self._find_source_question_ids(conn, int(question["session_id"]), str(question["question_text"] or "")):
                        question_ids.add(matched_id)
            placeholders = ",".join("?" for _ in question_ids)
            row_attempt = conn.execute(
                f"SELECT COALESCE(MAX(attempt_no), 0) AS max_attempt FROM attempts WHERE question_id IN ({placeholders})",
                tuple(question_ids),
            ).fetchone()
            attempt_no = int(row_attempt["max_attempt"] or 0) + 1
        row = conn.execute(
            "INSERT INTO attempts (question_id, attempt_no, answer_text, status, created_at) VALUES (?, ?, ?, 'answered', ?)",
            (question_id, attempt_no, answer_text, now),
        )
        conn.commit()
        attempt_id = row.lastrowid
        conn.close()
        return attempt_id

    def add_grade(self, question_id: int, attempt_id: int, grade: dict[str, Any]) -> None:
        conn = self.connect()
        now = __import__("time").strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            """
            INSERT INTO grades (question_id, attempt_id, correctness, completeness, clarity, evidence_use, overall_score, missed_points, feedback, hint, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                question_id,
                attempt_id,
                float(grade.get("correctness", 0) or 0),
                float(grade.get("completeness", 0) or 0),
                float(grade.get("clarity", 0) or 0),
                float(grade.get("evidence_use", 0) or 0),
                float(grade.get("overall_score", 0) or 0),
                json.dumps(grade.get("missed_points", []), ensure_ascii=False),
                grade.get("feedback") or "",
                grade.get("hint") or "",
                now,
            ),
        )
        conn.commit()
        missed_points = grade.get("missed_points", []) or []
        session_row = conn.execute(
            "SELECT q.session_id, s.config_json FROM questions q JOIN sessions s ON s.id = q.session_id WHERE q.id = ?",
            (question_id,),
        ).fetchone()
        if session_row:
            try:
                config = json.loads(session_row["config_json"] or "{}")
            except (json.JSONDecodeError, TypeError):
                config = {}
            if spaced_practice_enabled(config):
                self.sync_review_queue(session_row["session_id"], question_id, missed_points, float(grade.get("overall_score", 0) or 0))
        conn.close()

    def sync_review_queue(self, session_id: int, question_id: int, missed_points: list[str], overall_score: float) -> None:
        conn = self.connect()
        now_dt = __import__("datetime").datetime.now()
        now = now_dt.strftime("%Y-%m-%d %H:%M:%S")

        concepts = [str(point).strip() for point in missed_points if str(point).strip()] 
        for concept_key in concepts:
            existing = conn.execute(
                "SELECT id, review_count, mastery_score FROM review_queue WHERE session_id = ? AND question_id = ? AND concept_key = ?",
                (session_id, question_id, concept_key),
            ).fetchone()
            if existing:
                review_count = int(existing["review_count"] or 0) + 1
                mastery_score = min(1.0, float(existing["mastery_score"] or 0) + max(0.0, (overall_score - 3.0) / 10.0))
                due = next_review_at(review_count, overall_score, now_dt)
                priority_score = priority_for_schedule(overall_score, review_count)
                conn.execute(
                    "UPDATE review_queue SET priority_score = ?, due_at = ?, last_reviewed_at = ?, review_count = ?, mastery_score = ?, status = ? WHERE id = ?",
                    (priority_score, due.strftime("%Y-%m-%d %H:%M:%S"), now, review_count, mastery_score, "mastered" if mastery_score >= 0.8 else "pending", existing["id"]),
                )
            else:
                due = next_review_at(1, overall_score, now_dt)
                priority_score = priority_for_schedule(overall_score, 1)
                conn.execute(
                    """
                    INSERT INTO review_queue (session_id, question_id, concept_key, priority_score, due_at, last_reviewed_at, review_count, mastery_score, status, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, 1, 0, 'pending', ?)
                    """,
                    (session_id, question_id, concept_key, priority_score, due.strftime("%Y-%m-%d %H:%M:%S"), now, now),
                )

        existing_items = conn.execute(
            "SELECT id, review_count, mastery_score FROM review_queue WHERE question_id = ? AND status != 'mastered'",
            (question_id,),
        ).fetchall()
        if not concepts:
            for existing in existing_items:
                review_count = int(existing["review_count"] or 0) + 1
                mastery_score = min(1.0, float(existing["mastery_score"] or 0) + max(0.0, (overall_score - 3.0) / 10.0))
                due = next_review_at(review_count, overall_score, now_dt)
                priority_score = priority_for_schedule(overall_score, review_count)
                conn.execute(
                    "UPDATE review_queue SET priority_score = ?, due_at = ?, last_reviewed_at = ?, review_count = ?, mastery_score = ?, status = ? WHERE id = ?",
                    (priority_score, due.strftime("%Y-%m-%d %H:%M:%S"), now, review_count, mastery_score, "mastered" if mastery_score >= 0.8 else "pending", existing["id"]),
                )
        conn.commit()
        conn.close()

    def upsert_dialog_state(self, session_id: int, question_id: int, status: str, phase: str, nudge_count: int, hint_level: int, last_score: float | None, last_improvement: float | None) -> None:
        conn = self.connect()
        now = __import__("time").strftime("%Y-%m-%d %H:%M:%S")
        existing = conn.execute(
            "SELECT id FROM dialog_state WHERE session_id = ? AND question_id = ?",
            (session_id, question_id),
        ).fetchone()
        if existing:
            conn.execute(
                "UPDATE dialog_state SET status = ?, phase = ?, nudge_count = ?, hint_level = ?, last_score = ?, last_improvement = ?, updated_at = ? WHERE id = ?",
                (status, phase, nudge_count, hint_level, last_score, last_improvement, now, existing["id"]),
            )
        else:
            conn.execute(
                "INSERT INTO dialog_state (session_id, question_id, status, phase, nudge_count, hint_level, last_score, last_improvement, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (session_id, question_id, status, phase, nudge_count, hint_level, last_score, last_improvement, now),
            )
        conn.commit()
        conn.close()

    def add_dialog_turn(self, session_id: int, question_id: int, role: str, turn_type: str, content: str, hint_level: int = 0, attempt_id: int | None = None) -> int:
        conn = self.connect()
        now = __import__("time").strftime("%Y-%m-%d %H:%M:%S")
        row = conn.execute(
            "INSERT INTO dialog_turns (session_id, question_id, attempt_id, role, turn_type, content, hint_level, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (session_id, question_id, attempt_id, role, turn_type, content, hint_level, now),
        )
        conn.commit()
        turn_id = row.lastrowid
        conn.close()
        return turn_id

    def get_dialog_state(self, session_id: int, question_id: int):
        conn = self.connect()
        try:
            row = conn.execute(
                "SELECT * FROM dialog_state WHERE session_id = ? AND question_id = ?",
                (session_id, question_id),
            ).fetchone()
        except sqlite3.OperationalError:
            row = None
        conn.close()
        return row

    def get_dialog_turns(self, session_id: int, question_id: int):
        conn = self.connect()
        try:
            rows = conn.execute(
                "SELECT * FROM dialog_turns WHERE session_id = ? AND question_id = ? ORDER BY id ASC",
                (session_id, question_id),
            ).fetchall()
        except sqlite3.OperationalError:
            rows = []
        conn.close()
        return rows

    def get_recent_session_scores(self, limit: int = 8):
        conn = self.connect()
        rows = conn.execute(
            """
            SELECT s.id, s.title, s.updated_at, AVG(g.overall_score) AS average_score,
                   COUNT(DISTINCT g.question_id) AS graded_count
            FROM sessions s
            JOIN questions q ON q.session_id = s.id
            JOIN grades g ON g.question_id = q.id
            GROUP BY s.id
            ORDER BY s.updated_at DESC, s.id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        conn.close()
        return [dict(row) for row in reversed(rows)]

    def get_session_weak_points(self, session_id: int | None = None, limit: int = 12):
        conn = self.connect()
        query = """
            SELECT g.missed_points
            FROM grades g
            JOIN questions q ON q.id = g.question_id
        """
        params: list[Any] = []
        if session_id is not None:
            query += " WHERE q.session_id = ?"
            params.append(session_id)
        query += " ORDER BY g.id DESC"
        rows = conn.execute(query, tuple(params)).fetchall()
        conn.close()
        return aggregate_missed_points([row["missed_points"] for row in rows], limit)

    def get_review_queue(self, session_id: int | None = None, limit: int = 20):
        conn = self.connect()
        query = "SELECT * FROM review_queue WHERE status != 'mastered'"
        params: list[Any] = []
        if session_id is not None:
            query += " AND session_id = ?"
            params.append(session_id)
        query += " ORDER BY priority_score DESC, id DESC LIMIT ?"
        params.append(limit)
        rows = conn.execute(query, tuple(params)).fetchall()
        conn.close()
        return rows

    def get_due_review_queue(self, session_id: int | None = None, limit: int = 20):
        conn = self.connect()
        query = "SELECT * FROM review_queue WHERE status != 'mastered'"
        params: list[Any] = []
        if session_id is not None:
            query += " AND session_id = ?"
            params.append(session_id)
        query += " ORDER BY priority_score DESC, id DESC"
        rows = conn.execute(query, tuple(params)).fetchall()
        conn.close()
        due_rows = [row for row in rows if is_due(row["due_at"])]
        return due_rows[:limit]

    def _find_source_question_id(self, conn: sqlite3.Connection, review_session_id: int, question_text: str) -> int | None:
        review = conn.execute("SELECT source_type, source_value FROM sessions WHERE id = ?", (review_session_id,)).fetchone()
        if not review:
            return None

        candidates = conn.execute(
            """
            SELECT q.id, q.question_text
            FROM questions q
            JOIN sessions s ON s.id = q.session_id
            WHERE s.id != ? AND s.source_type = ?
              AND ((? <> '' AND s.source_value = ?) OR s.article_text = (SELECT article_text FROM sessions WHERE id = ?))
            """,
            (review_session_id, review["source_type"], review["source_value"] or "", review["source_value"] or "", review_session_id),
        ).fetchall()

        best_id = None
        best_score = 0.0
        target = question_text.casefold()
        for candidate in candidates:
            score = SequenceMatcher(None, target, str(candidate["question_text"] or "").casefold()).ratio()
            if score > best_score:
                best_score = score
                best_id = int(candidate["id"])
        return best_id if best_score >= 0.55 else None

    def _find_source_question_ids(self, conn: sqlite3.Connection, review_session_id: int, question_text: str) -> list[int]:
        review = conn.execute("SELECT source_type, source_value FROM sessions WHERE id = ?", (review_session_id,)).fetchone()
        if not review:
            return []
        candidates = conn.execute(
            """
            SELECT q.id, q.question_text
            FROM questions q
            JOIN sessions s ON s.id = q.session_id
            WHERE s.id != ? AND s.source_type = ?
              AND ((? <> '' AND s.source_value = ?) OR s.article_text = (SELECT article_text FROM sessions WHERE id = ?))
            """,
            (review_session_id, review["source_type"], review["source_value"] or "", review["source_value"] or "", review_session_id),
        ).fetchall()
        target = question_text.casefold()
        matches = []
        for candidate in candidates:
            score = SequenceMatcher(None, target, str(candidate["question_text"] or "").casefold()).ratio()
            if score >= 0.55:
                matches.append((score, int(candidate["id"])))
        return [question_id for _, question_id in sorted(matches, key=lambda item: item[0], reverse=True)]

    def get_attempt_history(self, question_id: int):
        conn = self.connect()
        question = conn.execute("SELECT * FROM questions WHERE id = ?", (question_id,)).fetchone()
        question_ids = {question_id}

        if question:
            source_id = question["source_question_id"] if "source_question_id" in question.keys() else None
            if source_id:
                question_ids.add(int(source_id))

            session = conn.execute("SELECT * FROM sessions WHERE id = ?", (question["session_id"] ,)).fetchone()
            if session and session["mode"] == "review":
                for matched_id in self._find_source_question_ids(conn, int(question["session_id"]), str(question["question_text"] or "")):
                    question_ids.add(matched_id)

        placeholders = ",".join("?" for _ in question_ids)
        rows = conn.execute(
            """
            SELECT a.id AS attempt_id, a.attempt_no, a.answer_text, a.created_at,
                   g.correctness, g.completeness, g.clarity, g.evidence_use,
                   g.overall_score, g.missed_points, g.feedback, g.hint,
                   g.created_at AS grade_created_at, q.session_id AS source_session_id,
                   q.question_text AS source_question_text
            FROM attempts a
            JOIN questions q ON q.id = a.question_id
            LEFT JOIN grades g ON g.attempt_id = a.id
            WHERE a.question_id IN (%s)
            ORDER BY a.created_at DESC, a.id DESC
            """ % placeholders,
            tuple(question_ids),
        ).fetchall()
        conn.close()
        return rows

    def get_latest_session_with_grades(self):
        conn = self.connect()
        row = conn.execute(
            """
            SELECT s.* FROM sessions s
            JOIN questions q ON q.session_id = s.id
            JOIN grades g ON g.question_id = q.id
            GROUP BY s.id
            ORDER BY s.updated_at DESC, s.id DESC
            LIMIT 1
            """
        ).fetchone()
        conn.close()
        return row

    def get_question_by_id(self, question_id: int):
        conn = self.connect()
        row = conn.execute("SELECT * FROM questions WHERE id = ?", (question_id,)).fetchone()
        conn.close()
        return row

    def get_first_pending_question(self, session_id: int):
        conn = self.connect()
        row = conn.execute(
            "SELECT * FROM questions WHERE session_id = ? AND status = 'pending' ORDER BY question_index ASC LIMIT 1",
            (session_id,),
        ).fetchone()
        conn.close()
        return row

    def get_question_latest_grade(self, question_id: int):
        conn = self.connect()
        row = conn.execute(
            "SELECT * FROM grades WHERE question_id = ? ORDER BY id DESC LIMIT 1",
            (question_id,),
        ).fetchone()
        conn.close()
        return row

    def get_session_by_id(self, session_id: int):
        conn = self.connect()
        row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        conn.close()
        return row

    def close_session(self, session_id: int) -> bool:
        conn = self.connect()
        now = __import__("time").strftime("%Y-%m-%d %H:%M:%S")
        row = conn.execute(
            "UPDATE sessions SET status = 'closed', updated_at = ? WHERE id = ?",
            (now, session_id),
        )
        conn.commit()
        changed = row.rowcount > 0
        conn.close()
        return changed
