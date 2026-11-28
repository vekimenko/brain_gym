# Implementation Progress

## Status
- Started: 2026-11-11
- Phase: Weak-point review loop complete; spaced repetition scheduling is next
- Current objective: keep the backend resilient, the browser flow coherent, and the weak-point summary useful for resumed sessions.

## Completed
- Reviewed the existing active-reading flow and separated reusable persistence, generation, and grading logic.
- Added the app entrypoint (`brain_gym_app.py`) and CLI parsing for live/offline flows.
- Created the implementation backlog and plan documents in `doc/`.
- Created the project structure under `app/`, `db/`, `services/`, `workflows/`, `ui/`, and `tests/`.
- Added the config helper, CLI parser, DB bootstrap, repo layer, and persistence for sessions, questions, attempts, and grades.
- Implemented offline question-bank generation and saved question persistence with resume support.
- Added the optional local grading path using sentence-transformers embeddings and key-point coverage.
- Updated the app to persist `key_points` and to allow resuming unfinished offline sessions via `--session-id`.
- Scaffolded a FastAPI + HTMX web UI for session creation, resume, question answering, and summary review.
- Polished the UI with clearer resume-state display, stronger summary analytics, and inline score feedback.
- Validated the project with `uv`-managed smoke tests for the web flow and key session routes.
- Added weak-point aggregation and a persistent prioritized `review_queue` updated after grading.
- Added `--mode review` CLI workflow for the latest graded session or a selected `--session-id`.
- Added focused review-service and repository unit tests.

## In progress
- Spaced repetition scheduling and due-item review remain the next domain-level feature.
- Prior-answer history display is a planned cross-flow feature: retrieve prior answers and grade scores for retries, resume, repeated rounds, and review.

## Next steps
1. Add spaced-repetition intervals and due-item scheduling to the review queue.
2. Add `--review --due-only` behavior and per-concept mastery cadence updates.
3. Expand the local grader with stronger mismatch detection for contradictions or missing required claims.
4. Continue validating the app against real question banks and answer examples.
5. Add richer browser-level transitions and analytics if product demand grows.
6. Implement previous-answer history display with scores in live retries, offline resume/repeated rounds, review prompts, and browser answer forms.
