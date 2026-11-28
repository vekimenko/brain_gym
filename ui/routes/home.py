from __future__ import annotations

from fastapi import APIRouter, Form, Request

from ui.deps import render_template
from db.repo import Repo

router = APIRouter(prefix="", tags=["home"])


@router.get("/")
async def home(request: Request):
    repo = Repo()
    rows = repo.connect().execute("SELECT * FROM sessions ORDER BY id DESC LIMIT 5").fetchall()
    due_count = len(repo.get_due_review_queue(limit=100))
    active_count = sum(1 for row in rows if row["status"] == "active")
    return render_template(request, "home.html", due_count=due_count, active_count=active_count, recent_sessions=rows)


@router.post("/source")
async def submit_source(request: Request, url: str | None = Form(default=None), youtube: str | None = Form(default=None), file: str | None = Form(default=None), text: str | None = Form(default=None)):
    return render_template(request, "home.html", source={"url": url, "youtube": youtube, "file": file, "text": text})
