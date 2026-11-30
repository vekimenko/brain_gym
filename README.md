# Brain Gym — Active Reading

Brain Gym is an active-reading app that turns an article into a guided practice loop.
It supports both live practice and offline question-bank workflows, persists progress in SQLite,
and helps the user keep returning to weak points until they improve.

## What it does

1. Accepts an article from a URL, YouTube transcript, local file, or pasted text.
2. Generates questions grounded in the article content.
3. Lets the user answer either live or later from saved question sets.
4. Grades answers either with the existing LLM rubric or locally with sentence-transformers.
5. Tracks correctness, completeness, clarity, evidence use, and missed points.
6. Generates follow-up questions from weak areas.
7. Saves progress in SQLite so sessions can be resumed, reviewed, or re-run later.

This is retrieval practice (the "testing effect") applied to real reading — one of the more promising ways to keep cognition active.

## Modes

### Live mode
Live mode is the most direct workflow:
1. Generate a question.
2. User answers it.
3. LLM scores the answer.
4. Show feedback and a hint.
5. Retry until the target score is reached or the user skips.
6. Continue to the next question.

Example:

```bash
uv run python brain_gym_app.py --mode live --file article.txt --target-score 4.5 --max-retries 2
```

### Offline mode
Offline mode creates a saved question bank in SQLite, letting the user answer questions later:
1. Generate a question set.
2. Save it to SQLite.
3. User answers questions from the database.
4. Grade the saved answers.
5. Generate another round based on missed points.
6. Repeat as needed.

Example:

```bash
uv run python brain_gym_app.py --mode offline --file article.txt --questions 5 --rounds 3
```

Offline grading can be run entirely without an LLM by adding `--offline-grading`:

```bash
uv run python brain_gym_app.py --mode offline --file article.txt --questions 5 --offline-grading
```

You can resume a session later with:

```bash
uv run python brain_gym_app.py --mode offline --session-id 12 --offline-grading
```

### Dialog mode

Dialog mode is an adaptive coaching loop for questions whose graded answers do not reach the target score:
1. Grade the answer and identify the highest-impact missed point or weak rubric dimension.
2. Send a short, supportive nudge and invite one revised attempt.
3. Compare the new score with the previous attempt and escalate hints only if improvement is insufficient.
4. End after the target score is reached, the dialog turn limit is reached, or the user skips.
5. Preserve coaching state and attempt history so an interrupted session can resume.

Planned command:

```bash
uv run python brain_gym_app.py --mode live --file article.txt --dialog --dialog-max-turns 4
```

The browser will show the coach response alongside the rubric and attempt history. Deep discussion will be a later opt-in phase, followed by feature-flagged multi-persona conversations.

### Review mode
Review mode is designed to re-visit weak points from previous sessions and generate follow-up practice around the user’s gaps.

Example:

```bash
uv run python brain_gym_app.py --mode review --session-id 12
uv run python brain_gym_app.py --mode review --due-only
```

Due-only review uses the 1, 3, 7, 14, and 30-day spaced-repetition intervals. Spaced-practice queue updates are disabled by default; enable them per session with `--spaced-practice`, the browser setting, or `SPACED_PRACTICE_ENABLED=true`.

### Web UI (React + FastAPI)
The project includes a modern React browser UI built on FastAPI and SQLite. The production React bundle is served directly by Uvicorn:

```bash
uv run uvicorn ui.main:app --reload
```

Then open:
- `http://localhost:8000/` to create a new session
- `http://localhost:8000/sessions/resume` to continue an in-progress session
- `http://localhost:8000/sessions/{session_id}/summary` to review analytics

For frontend development, use `npm run dev` from `ui/frontend`; the Vite server proxies `/api` to Uvicorn on port 8000. The UI invokes the existing backend services rather than duplicating study logic in JavaScript.

### Mixed mode
A future-mode option that allows the user to generate one bank and then choose whether to practice live, offline, or review weak points.

## Setup

Use the repo's managed Python environment via `uv`:

```bash
cd brain-gym
uv sync
```

Set the LLM keys and model settings in `.env` or your shell if you want the LLM-based grading path:

```bash
# .env
LLM_API_KEY=sk-...
LLM_MODEL=gpt-4.1-mini
LLM_GRADE_MODEL=gpt-4.1-mini
LLM_BASE_URL=https://api.openai.com/v1
```

Optional:

```bash
export LLM_API_KEY=sk-...
export LLM_MODEL=gpt-4.1-mini
export LLM_GRADE_MODEL=gpt-4.1-mini
export LLM_BASE_URL=https://api.openai.com/v1
```

## Usage

```bash
uv run python brain_gym_app.py --mode live --url https://example.com/article
uv run python brain_gym_app.py --mode live --youtube https://www.youtube.com/watch?v=...
uv run python brain_gym_app.py --mode live --file article.txt
uv run python brain_gym_app.py --mode live --text "Paste article content here"

uv run python brain_gym_app.py --mode offline --file article.txt --questions 5 --rounds 3
uv run python brain_gym_app.py --mode offline --file article.txt --questions 5 --offline-grading
uv run python brain_gym_app.py --mode offline --session-id 12 --offline-grading
uv run python brain_gym_app.py --mode review --session-id 12
uv run python brain_gym_app.py --mode review --due-only
uv run python brain_gym_app.py --mode mixed --file article.txt --practice-mode offline
uv run python brain_gym_app.py --mode mixed --file article.txt --practice-mode live
uv run python brain_gym_app.py --help
```

## SQLite-backed progress

The app keeps learning progress in the local SQLite database (`reading_sessions.db`).
This includes:
- sessions
- questions
- attempts
- grades
- missed-point tags
- saved `key_points` for local offline grading
- review queue and scheduling data (planned next)

This makes it possible to resume sessions, re-grade content, and revisit weak points.

## Scoring model

Answers are evaluated on:
- correctness
- completeness
- clarity
- evidence use
- overall score

The app also records:
- missed points
- short feedback
- improvement hints

For offline grading, the local evaluator uses:
- sentence embedding similarity between the ideal answer and the user answer
- per-key-point coverage checks
- a simple lexical overlap fallback when the model is unavailable
- explicit contradiction checks for negation, opposing terms, and conflicting numbers

## Current roadmap status

Implemented:
- CLI app entrypoint
- SQLite bootstrap and repo layer
- article loading from URL, text, file, and YouTube transcript
- live workflow
- offline workflow
- resumable offline sessions
- optional local offline grading via sentence-transformers
- saved `key_points` metadata for local grading
- FastAPI + HTMX browser UI for session creation, resume, and summary review
- inline score feedback and improved resume / summary UX
- CLI weak-point review mode with persistent prioritized review queue entries
- Adaptive dialog state/turn persistence shared by CLI and React/FastAPI coaching panels
- Opt-in multi-persona discussion rounds with Tutor, Peer, and Challenger voices

Planned next:
- adaptive dialog nudges and capped hint escalation for weak answers
- resumable dialog state and dialog turn history
- feature-flagged deep-discussion follow-ups grounded in the article
- richer multi-persona personalization and live moderator orchestration beyond the MVP persona round
- spaced-repetition scheduling with 1, 3, 7, 14, and 30-day intervals
- stronger weak-point queue generation from offline misses
- mixed-mode browser launch with live/offline practice selection
- richer browser analytics and cross-session performance dashboards
- browser due-review launch, live/offline/mixed session selection, and navigation between workflows
- previous-answer and score history in retry, resume, repeated-round, review, and browser prompts

## Notes on the science

Observational studies consistently link cognitively stimulating activity
(reading, games, courses) with lower dementia risk, though causality is not
proven and no intervention is guaranteed to prevent dementia. Physical
exercise, blood-pressure control, hearing, sleep, and social contact belong
in the mix too.
