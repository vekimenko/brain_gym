from __future__ import annotations

from fastapi import APIRouter, Form, Request

from ui.deps import render_template

router = APIRouter(prefix="", tags=["home"])


@router.get("/")
async def home(request: Request):
    return render_template(request, "home.html")


@router.post("/source")
async def submit_source(request: Request, url: str | None = Form(default=None), youtube: str | None = Form(default=None), file: str | None = Form(default=None), text: str | None = Form(default=None)):
    return render_template(request, "home.html", source={"url": url, "youtube": youtube, "file": file, "text": text})
