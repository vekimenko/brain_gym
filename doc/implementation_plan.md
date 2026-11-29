# Brain Gym Implementation Plan

## Objective
Build a modular active-reading app that supports both live and offline study loops, persists progress in SQLite, and can evolve into a richer product with scheduling, analytics, and UI layers.

## Target user experience
The app should let a user:
- Provide an article source (URL, YouTube transcript, file, or pasted text)
- Generate questions grounded in the source material
- Answer questions live or later from saved sets
- Receive automated scoring with correctness, completeness, clarity, and evidence-use metrics
- Receive targeted feedback and hints for improvement
- Retry weak questions until the user reaches a target score or skips them
- Continue with follow-up questions tied to missed content
- Revisit missed concepts across sessions with a spaced-repetition flow
- Review prior answers and recorded scores before revising or re-answering the same question

## Product goals
1. Keep the existing active-reading workflow working in a stable, testable way.
2. Add a persistent SQLite-based session store for progress and history.
3. Support both live and offline modes with a clear, consistent CLI.
4. Design the app to make later web or desktop expansion straightforward.
5. Prepare the structure for feature flags, advanced scheduling, and analytics.

## High-level architecture

### 1. App layer
- CLI entrypoints for user interactions
- Session orchestration
- Source ingestion and article validation
- Mode selection (`live`, `offline`, `mixed`, `review`)
- Output formatting for progress, summaries, and hints

### 2. Domain layer
- `ArticleSource`
- `Session`
- `Question`
- `Attempt`
- `Grade`
- `ReviewItem`
- `ProgressSnapshot`

### 3. Services layer
- `ArticleLoader`: fetch and normalize article text from URL, file, transcript, or text input
- `QuestionGenerator`: produce grounded questions, optionally focused on weak points
- `AnswerJudge`: evaluate answer quality using rubric metrics
- `ProgressStore`: save/load sessions and attempts
- `ReviewScheduler`: schedule weak topics for future practice
- `RecommendationEngine`: choose the next question or follow-up focus
- `AttemptHistoryService`: load prior answers and grades for retries, resume, and review

### 4. Data layer
SQLite tables and schema to support:
- `sessions`
- `questions`
- `attempts`
- `grades`
- `sources`
- `review_queue`
- `metrics_summary`
- `user_preferences`

### 5. Future UI layer
- Optional web frontend using FastAPI or Flask
- Optional desktop app shell (Tauri / Electron / PyQt)
- Shared backend API for both frontends

## Feature set

### Feature group A — Core active reading
- Article upload from URL, file, YouTube transcript, or pasted text
- Question generation with requested depth and count
- Structured answer grading
- Feedback and hint generation
- Retry loop for live questions
- Follow-up question generation based on missed points
- Session summary and saved history
- Previous-answer history with copy/reference support and associated attempt scores

### Feature group B — Offline and review workflow
- Save generated bank to SQLite
- Allow user to answer stored questions later
- Grade saved answers in batch
- Resume or continue sessions
- Review only weak points from prior sessions
- Human-in-the-loop answer entry from DB browser or CLI
- Optional offline grading using a local sentence-transformer model and key-point coverage checks
- Persist `key_points` alongside each saved question so a later grading pass can run without LLM access
- Retrieve and display previous answers and grades for resumed, retried, repeated, or reviewed questions

### Feature group C — Progress intelligence
- Track per-question and per-session scoring trends
- Compute averages, streaks, weakest topic areas
- Support review scheduling with spaced repetition logic
- Detect repeated mistakes and re-target them

### Feature group D — Advanced options
- Mixed mode: generate a bank once and then either live or offline practice
- Difficulty ladder: adjust question complexity based on score
- Spaced repetition: schedule reviews at progressive intervals
- Multimodal source support: article text + notes + transcript context
- Personalization: user goals, subject areas, question preferences
- A FastAPI + HTMX frontend layer that sits on top of the Python backend without duplicating business logic
- Optional desktop frontend later if product demands richer client-side interactions

## Phase plan

### Phase 0 — Baseline audit and cleanup
Goals:
- Confirm current script behavior and identify retained logic worth preserving
- Separate model logic from app logic
- Define the minimum stable API to implement before broader features

Steps:
1. Inventory current script responsibilities
2. Identify reusable functions for article loading, LLM calls, and grading
3. Decide which features belong in v1 vs later phases
4. Freeze the CLI contract for live/offline modes

Outputs:
- Shared service boundary map
- App feature scope document
- MVP CLI specification

### Phase 1 — App skeleton and persistence
Goals:
- Establish a clean app structure and SQLite schema
- Enable session creation and tracking

Steps:
1. Create packages/modules:
   - `app/cli.py`
   - `app/session_manager.py`
   - `app/config.py`
   - `app/models.py`
   - `app/db.py`
   - `services/article_loader.py`
   - `services/question_service.py`
   - `services/grading_service.py`
   - `services/review_service.py`
2. Define SQLite migration/bootstrap logic
3. Create tables for sessions, questions, attempts, grades, review queue
4. Add helper queries for pending questions, scored attempts, and weak-point summaries
5. Add CLI entrypoint with `--mode` support and required source arguments
6. Add repository queries joining attempts and grades for prior-answer history

Outputs:
- Bootstrapped app shell
- SQLite schema ready for development
- Basic session creation flow

### Phase 2 — Core live flow
Goals:
- Support the interactive practice loop end-to-end

Steps:
1. Implement article source loading from URL/file/text/Youtube
2. Build question generation from source text
3. Present the user with one question at a time
4. Capture answer input from terminal
5. Call LLM grading service
6. Save attempt and grade records to SQLite
7. Show feedback + hint + missed points
8. Before each retry or re-presentation, show prior answers and their recorded scores
9. Retry loop until score threshold or skip
10. Continue with new questions until user exits
11. Save final session status and summary

Outputs:
- Working live study mode
- Persisted attempt and grading history
- Session summary output

### Phase 3 — Core offline flow
Goals:
- Support generated question sets stored for later answer entry

Steps:
1. Save a question bank to SQLite with status metadata
2. Allow retrieval of pending questions by session
3. Allow answer entry through CLI or manual DB interaction
4. Grade answers in batch using the same LLM judge logic
5. Save per-question metrics and missed points
6. Generate follow-up questions targeting previously missed content
7. Record completed offline session state
8. Add an `--offline-grading` mode that uses sentence-transformer similarity and key-point coverage without an LLM call
9. Store `key_points` per question and allow `--session-id` resumption of any unfinished offline session
10. Show prior answers and scores whenever a resumed or repeated question has attempt history

Outputs:
- Working offline study mode
- Database-driven question and answer lifecycle
- Local, offline grading path that preserves the same scoring structure as the LLM-based evaluator

### Phase 4 — Review and weak-point loop
Goals:
- Turn the app into a genuine learning system rather than a single pass

Steps:
1. Store missed-point tags from each grade
2. Aggregate those tags across sessions
3. Build a `review_queue` that prioritizes repeated misses
4. Optionally allow the user to review only the weakest concepts
5. Generate follow-up questions that reference previously missed ideas
6. Label sessions as `new`, `review`, or `mastered`
7. Add score thresholds to mark a concept as sufficiently learned
8. Include prior answer/score history in the review prompt so users can revise earlier work

Outputs:
- Weighted weak-point review loop
- Repeat-focused training behavior

### Phase 5 — Spaced repetition and scheduling
Goals:
- Add retention-oriented review cadence

Steps:
1. Define review intervals: 1 day, 3 days, 7 days, 14 days, 30 days
2. Track next_review_at timestamps per concept/question
3. Prioritize items that are due soon or have high error frequency
4. Implement a scheduler that surfaces due items before new ones
5. Provide optional `--review` command to launch due review sessions
7. Surface prior answer and score history before due-item re-attempts
6. Extend metrics to include mastery trend over time

Outputs:
- Due-item scheduler
- Spaced repetition mode

### Phase 6 — Analytics and personalization
Goals:
- Turn the saved session history into actionable learning analytics and weak-point summaries.

Steps:
1. Aggregate question-level grade metrics for each session.
2. Surface average score, weak-point lists, and answer count in the UI.
3. Track concepts that recur as misses across sessions.
4. Prioritize follow-up review items by frequency and recency.
5. Prepare a review queue for future scheduler integration.

Outputs:
- Session summary analytics that work in the browser
- Better weak-point recommendations for resumed or completed sessions
- Clean path into a richer personal learning dashboard

### Phase 7 — Web UI refinement and product polish
Goals:
- Make the server-rendered UI feel complete and coherent while preserving the backend architecture.

Steps:
1. Keep the FastAPI + HTMX app as the default UI for now.
2. Add inline score cards and smoother question transitions.
3. Improve resume-state labels and summary views for active/incomplete sessions.
4. Keep the backend as the source of truth for grading and persistence.
5. Only expand to a heavier frontend if the product requires richer client-side interactions.
6. Display prior-answer history, attempt scores, and feedback beside or above the current answer field for repeated questions.

Outputs:
- A lightweight, maintainable UI layer
- Better user confidence in the actual study loop
- A clean upgrade path to a more advanced frontend later without a rewrite
Goals:
- Turn user performance into actionable recommendations

Steps:
1. Aggregate per-topic performance across questions and sessions
2. Compute average correctness, completeness, and clarity by level
3. Track mastery score per question cluster or topic cluster
4. Recommend question difficulty, review cadence, and focus areas
5. Identify patterns like recurring confusion or answer-length issues
6. Allow per-user preference tuning: target score, review volume, tone of feedback

Outputs:
- Progress dashboard data model
- Recommendation engine
- Session analytics summary

### Phase 7 — Mixed mode and UI readiness ✅ Implemented
Goals:
- Prepare for non-CLI experiences

Steps:
1. Add `mixed` mode: generate a set, then let the user choose live/offline practice
2. Add command to resume incomplete sessions
3. Build API layer for a web UI or desktop shell
4. Ensure all session operations are backend-driven and serializable
5. Add config-driven environment variables for LLM model selection and review rules

Outputs:
- Mixed-mode flows
- Backend ready for UI integration

## Dialog mode workstream

### Feature group E — Adaptive tutor dialog

Dialog mode turns a weak answer from a one-shot grade into a short coaching loop. It remains grounded in the article and the question's ideal answer; it must never reward unsupported claims or expose the full ideal answer as the first hint.

Behavioral state machine:
1. Present a question and collect one answer.
2. Grade the attempt and persist attempt/grade history.
3. If the overall score meets the target and required rubric dimensions are acceptable, mark the question strong and continue.
4. Otherwise, send a short nudge tied to the highest-impact missed point or weakest rubric dimension.
5. If the revised answer does not improve by the configured minimum delta, escalate from prompt to narrower hint to a guided clue.
6. Stop after `dialog_max_turns` or when the user skips; persist partial progress and allow resume.
7. Future deep-discussion mode may extend the same turn log with open-ended follow-up questions, explanations, and synthesis prompts.

Implementation rules:
- A retry is an attempt, not a mutation of an existing answer.
- Keep `target_score`, `dialog_max_turns`, `hint_start_level`, and `minimum_improvement` in session configuration with safe defaults.
- Improvement is measured by overall score delta and by recovery in missed points or weak rubric dimensions; a score-only tie is not considered improvement.
- Hint escalation is capped; the final permitted hint may guide the answer but must not be a fully prewritten ideal response.
- Preserve an explicit `skipped`, `completed`, or `active` dialog state for resume/recovery.
- Reuse the existing history repository; do not duplicate answer text outside `attempts` and `grades`.

### Dialog persistence additions

Add a `dialog_state` table:
```sql
CREATE TABLE dialog_state (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL,
    question_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    phase TEXT NOT NULL DEFAULT 'graded',
    nudge_count INTEGER NOT NULL DEFAULT 0,
    hint_level INTEGER NOT NULL DEFAULT 0,
    last_score REAL,
    last_improvement REAL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(session_id) REFERENCES sessions(id),
    FOREIGN KEY(question_id) REFERENCES questions(id)
);
```

Add a `dialog_turns` table for coach/user traceability:
```sql
CREATE TABLE dialog_turns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL,
    question_id INTEGER NOT NULL,
    attempt_id INTEGER,
    role TEXT NOT NULL,
    turn_type TEXT NOT NULL,
    content TEXT NOT NULL,
    hint_level INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY(session_id) REFERENCES sessions(id),
    FOREIGN KEY(question_id) REFERENCES questions(id),
    FOREIGN KEY(attempt_id) REFERENCES attempts(id)
);
```

Roles and turn types must remain an extensible enum-compatible design: initial coach/user turns, `nudge`, `hint`, `guided_clue`, and later `discussion`/persona turns.

### Dialog implementation phases

#### Dialog Phase 1 — State machine and services
- Add `services/dialog_service.py` with prompt selection, escalation, improvement detection, and stop/continue decisions.
- Add `workflows/dialog_mode.py` as an opt-in wrapper around live and resumable question flows.
- Add CLI options for `--dialog`, `--dialog-max-turns`, `--dialog-min-improvement`, and optional `--dialog-tone`.
- Keep `live` behavior backward compatible; dialog mode is enabled explicitly initially.

Acceptance: weak answers receive a contextual nudge, repeated weak attempts escalate predictably, strong answers bypass nudges, and skip/stop paths persist clean state.

#### Dialog Phase 2 — React/FastAPI integration
- Extend answer submission responses with dialog state, coach message, hint level, improvement status, and remaining turns.
- Add a chat-style coaching panel beneath or alongside the answer field while retaining the existing rubric score cards and attempt history.
- Add a retry action and skip/continue controls; prevent regrading without creating a new attempt.
- Add an API endpoint or response shape for dialog turns and resume state.

Acceptance: browser and CLI apply identical state-machine decisions and both preserve the same attempt/grade/dialog records.

#### Dialog Phase 3 — Deep discussion
- Add a user-controlled discussion continuation after strong completion or after a capped nudge loop.
- Generate source-grounded follow-up prompts, ask the user to justify or challenge a conclusion, and summarize emerging misconceptions.
- Attach discussion turns to the existing question/session context and grade optional explanation turns when requested.
- Keep deep discussion behind a feature flag until quality and latency are measured.

#### Dialog Phase 4 — Multi-persona conversations ✅ MVP implemented
- Introduce a persona interface (`TutorPersona`, `PeerPersona`, `ChallengerPersona`) with system prompt, voice, boundaries, and turn permissions.
- Orchestrate multiple personas through a moderator; render messages as a close-friends-style conversation rather than exposing raw agent internals.
- Require user controls for personas, turn count, and discussion depth, plus a stop control and source-grounding requirement.
- Make conversation turns analytics and fact-check safety metadata optional rather than changing core grading persistence.

### Testing plan
- Unit tests for state transitions, capped escalation, improvement detection, retry exhaustion, and skip/resume behavior.
- Service tests using stable grade fixtures plus CLI and React API tests for the same weak-answer sequence.
- Browser tests for nudge rendering, retry attempt creation, history refresh, remaining-turn display, and ending discussion.
- Offline-grading tests ensure local missed-point data can drive nudges and hints without an LLM.

### Phase 8 — Optional web app or desktop shell ✅ Implemented (FastAPI + HTMX)
Goals:
- Provide a more user-friendly interface

Web app options:
- FastAPI + SQLite + HTML/JS frontend
- Machine-friendly API endpoints:
  - `/sessions/create`
  - `/sessions/{id}/questions`
  - `/questions/{id}/answer`
  - `/grades/{id}`
  - `/sessions/{id}/summary`

Desktop options:
- Tauri or Electron for local app shell
- Browser-style UI backed by the same SQLite and service layer

Outputs:
- UI front-end ready to use with same backend logic
- Reduced user friction for ongoing learning sessions

## Additional options and expansions

### 1. Mixed mode
Use case:
- Generate once, then let user decide whether to answer immediately or later

Implementation:
- Create a session with `mode = mixed`
- Store generated questions with a status of `ready`
- Let user pick `live`, `manual answer entry`, or `batch judge`
- Reuse same services for generation and grading

### 2. Difficulty ladder
Use case:
- Adjust question complexity to the user’s ability

Implementation:
- Score each answer and classify as `easy`, `medium`, `hard`
- Raise or lower difficulty thresholds based on score trend
- Select question level distribution dynamically:
  - low score => more recall/support tasks
  - high score => more inference/synthesis tasks

### 3. Spaced repetition review
Use case:
- Revisit missed material at increasing intervals

Implementation:
- Track `last_reviewed_at` and `next_review_at`
- On each grade, update a retention score
- Re-prioritize when due
- Recommend due items before brand-new material

### 4. Multi-source context blending
Use case:
- Learn from article + notes + transcript together

Implementation:
- Allow a session to include additional context text or note attachments
- Add a source-type value to the database
- Blend all context into prompt generation
- Keep each question tagged to the source or evidence it came from

### 5. Personalization and user profiles
Use case:
- Tailor question style and target difficulty to each user

Implementation:
- Add `user_preferences` table
- Include learning goals, preferred question counts, preferred difficulty range
- Save continuous tuning observations to user profile

### 6. Web or desktop front-end
Use case:
- Better UX than the terminal workflow

Implementation:
- Use the same backend services but wrap them in HTTP endpoints or desktop IPC calls
- Maintain session state in SQLite to avoid losing progress
- Let UI handle display of progress metrics, hints, and review queue

## Recommended implementation sequence

1. Stabilize CLI and app structure
2. Build SQLite schema and session lifecycle
3. Implement live mode
4. Implement offline mode
5. Add weak-point review loop
6. Add spaced repetition
7. Add analytics and recommendations
8. Add mixed mode and UI options

## Risks and mitigations

### Risk: LLM output variability
Mitigation:
- Use structured JSON prompts
- Validate response shape before persisting
- Add retry/fallback logic for malformed responses

### Risk: Incomplete app boundaries
Mitigation:
- Separate service and domain code early
- Keep database and CLI orchestration decoupled from LLM prompting details

### Risk: Review logic becomes too complex too early
Mitigation:
- Start with simple missed-point aggregation
- Add scheduling only after core live/offline flows work reliably

### Risk: Scope creep from optional features
Mitigation:
- Prioritize `core + review + scheduling` before web UI
- Put non-essential features behind explicit milestones

## Definition of done for MVP
The MVP is complete when:
- A user can run live mode end-to-end with a file or URL input
- A user can run offline mode end-to-end with saved SQLite questions
- Questions are generated, answered, and graded with metrics
- Progress is saved in SQLite
- Weak points can drive follow-up question generation
- The CLI help and app entrypoints behave consistently

## Definition of done for v2
The v2 release is complete when:
- Spaced repetition is active
- Review queue and analytics are functioning
- Mixed mode is supported
- The backend is ready for UI integration

## Suggested next-session task breakdown

### Session 1
- Build app module structure
- Create database bootstrap and schema
- Connect article loading to the CLI

### Session 2
- Implement live flow end-to-end
- Add score and hint output

### Session 3
- Implement offline flow and question bank persistence

### Session 4
- Add review loop and missed-point follow-up generation

### Session 5
- Add spaced repetition and scheduling

### Session 6
- Add analytics and recommendation data model

### Session 7
- Add mixed mode and UI API layer

## Success metrics
- Live mode completes without data loss
- Offline mode reliably saves and grades stored questions
- Follow-up question generation uses previous misses effectively
- Review flow reduces repeated mistakes over time
- App remains modular for the next feature iteration

## Open design decisions to confirm later
1. Should question generation produce one question at a time or batches?
2. Should the app support multiple users or a single-user local profile?
3. Should review scheduling be based on concept clusters or individual question IDs?
4. Should the final user-facing product be terminal-first or UI-first?
5. Should the project keep using the current `reading_sessions.db` file or introduce a dedicated app database?

## Appendix: example roadmap summary
- MVP: live + offline + persistence
- v1.1: review and weak-point loops
- v1.2: spaced repetition and analytics
- v2: mixed mode and web/desktop UI

## Implementation notes
- Keep the domain model explicit and small
- Prefer SQLite tables that map directly to user workflows rather than overly normalized schema early
- Maintain prompt and grading logic as service functions that can be unit-tested separately
- Add API contracts for future UI consumption before frontend work begins
