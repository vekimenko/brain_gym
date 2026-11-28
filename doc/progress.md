# Implementation Progress

## Status
- Started: 2026-11-11
- Phase: Spaced-repetition scheduling complete; previous-answer history UI and remaining browser polish are next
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
- Added 1/3/7/14/30-day spaced-repetition scheduling to review queue entries.
- Added `--mode review --due-only` filtering and per-concept mastery progression.
- Added CLI previous-answer history for live retries and offline resume prompts.

## In progress
- Previous-answer history display remains an outstanding cross-flow feature for live, offline, review, and browser UI.

## Next steps
1. Display previous-answer history in review prompts and browser answer forms.
2. Add richer browser-level transitions and analytics.
3. Expand the local grader with stronger mismatch detection for contradictions or missing required claims.
4. Continue validating the app against real question banks and answer examples.
