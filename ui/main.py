from __future__ import annotations

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from app.config import load_env

load_env()

from ui.routes.api import router as api_router

app = FastAPI(title="Brain Gym UI", version="0.1.0")
app.mount("/static", StaticFiles(directory="ui/static"), name="static")
app.mount("/assets", StaticFiles(directory="ui/frontend/dist/assets"), name="react-assets")

app.include_router(api_router)


@app.get("/{full_path:path}")
async def react_app(full_path: str):
    index_file = "ui/frontend/dist/index.html"
    return FileResponse(index_file)
