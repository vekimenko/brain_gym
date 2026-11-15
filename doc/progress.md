# Implementation Progress

## Status
- Started: 2026-11-11
- Phase: Offline workflow complete; FastAPI + HTMX UI polish complete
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

## In progress
- Review-mode weak-point targeting and spacing logic remain the next domain-level feature beyond the current UI polish.

## Next steps
1. Add a dedicated review/retry workflow for weak points from prior offline sessions.
2. Expand the local grader with stronger mismatch detection for contradictions or missing required claims.
3. Continue validating the app against real question banks and answer examples.
4. Add stronger review scheduling and follow-up generation for resumed offline sessions.
5. Connect offline grading results to a real weak-point queue so the app can automatically re-ask missed concepts.
6. Add a richer browser-level UX for transitions between question batches and session summaries if product demand grows.
