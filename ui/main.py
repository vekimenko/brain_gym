from __future__ import annotations

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from ui.routes.home import router as home_router
from ui.routes.questions import router as questions_router
from ui.routes.sessions import router as sessions_router
from ui.routes.summary import router as summary_router
from ui.routes.api import router as api_router

app = FastAPI(title="Brain Gym UI", version="0.1.0")
app.mount("/static", StaticFiles(directory="ui/static"), name="static")

app.include_router(home_router)
app.include_router(sessions_router)
app.include_router(questions_router)
app.include_router(summary_router)
app.include_router(api_router)


@app.get("/")
async def root():
    return {"message": "Brain Gym UI is running"}
