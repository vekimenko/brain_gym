from __future__ import annotations

import argparse


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Brain Gym active-reading app")
    parser.add_argument("--mode", choices=["live", "offline", "review", "mixed"], default="live")
    parser.add_argument("--url", help="URL to fetch and read")
    parser.add_argument("--youtube", help="YouTube video URL to transcribe")
    parser.add_argument("--file", help="Path to a local article file")
    parser.add_argument("--text", help="Pasted article text")
    parser.add_argument("--session-id", type=int, help="Resume an existing session or select one for review")
    parser.add_argument("--resume-session-id", dest="resume_session_id", type=int, help="Resume an existing offline session")
    parser.add_argument("--questions", type=int, default=10, help="Questions per round")
    parser.add_argument("--rounds", type=int, default=3, help="Maximum offline rounds")
    parser.add_argument("--target-score", type=float, default=4.5, help="Target score for a live answer to count as strong")
    parser.add_argument("--max-retries", type=int, default=3, help="Maximum retries per question")
    parser.add_argument("--dialog", action="store_true", help="Enable adaptive coaching dialog for weak answers")
    parser.add_argument("--dialog-max-turns", type=int, default=3, help="Maximum coaching revisions per question")
    parser.add_argument("--dialog-min-improvement", type=float, default=0.25, help="Minimum score improvement before hint escalation changes")
    parser.add_argument("--dialog-tone", choices=["supportive", "direct"], default="supportive", help="Coach response tone")
    parser.add_argument("--deep-discussion", action="store_true", help="Enable optional source-grounded deep discussion after the coaching loop")
    parser.add_argument("--multi-persona", action="store_true", help="Enable an opt-in tutor, peer, and challenger conversation round")
    parser.add_argument("--persona", action="append", choices=["tutor", "peer", "challenger"], help="Participating persona (repeat to select multiple)")
    parser.add_argument("--persona-max-turns", type=int, default=3, help="Maximum persona turns in a moderated round")
    parser.add_argument("--offline-grading", action="store_true", help="Use local sentence-embedding grading instead of LLM grading for offline answers")
    parser.add_argument("--model", help="Generation model override")
    parser.add_argument("--grade-model", help="Grading model override")
    parser.add_argument("--due-only", action="store_true", help="In review mode, include only weak points whose next review date is due")
    parser.add_argument("--spaced-practice", action="store_true", help="Enable spaced-practice review queue updates for this session")
    parser.add_argument("--practice-mode", choices=["live", "offline"], help="Choose mixed-mode practice behavior without an interactive prompt")
    return parser
