# Implementation Progress

## Status
- Started: 2026-11-11
- Phase: React web interface migration complete; ongoing real-world validation remains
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
- Added local contradiction, opposing-term, and conflicting-number mismatch detection.
- Added `--mode review --due-only` filtering and per-concept mastery progression.
- Added CLI previous-answer history for live retries and offline resume prompts.

## In progress
- Adaptive CLI and React dialog mode: weak-answer nudges, capped hint escalation, turn-limit handling, skip controls, and persistent dialog state/turn records are implemented.
- Browser answer forms now expose read-only prior answers, scores, metrics, feedback, and copy-and-adjust controls.
- Session summaries now include completion progress, rubric averages, strong-answer counts, and recent cross-session trends.
- Added CLI mixed mode to generate one bank and choose live or offline practice.
- Added browser due-review launch, mode-aware session creation, dashboard navigation, and JSON API endpoints.
- Migrated the browser application to a production React/Vite SPA with learning-dashboard navigation.
- Added feature-flagged, source-grounded deep discussion prompts after completed or skipped coaching loops.
- Added the opt-in multi-persona MVP with Tutor, Peer, and Challenger moderator turns stored in dialog history.

## Next steps
1. Continue validating live/offline/mixed/review flows against real question banks and answer examples.
2. Plan adaptive dialog mode in implementation docs: persist coaching state and turn traces, escalate hints only after weak attempts, and keep the loop resumable.
3. Implement dialog mode first in CLI/live and FastAPI/React, then add controlled deep discussion.
4. Define persona interfaces and a moderator contract for later multi-persona, close-friends-style chats.
5. Persona MVP supports configurable persona selection and moderator turn limits across CLI/API/session configuration. ✅
6. Add desktop packaging or richer browser personalization only if product demand grows.
