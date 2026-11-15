from __future__ import annotations

from fastapi import Request
from fastapi.templating import Jinja2Templates

from db.repo import Repo

TEMPLATES = Jinja2Templates(directory="ui/templates")


def get_repo() -> Repo:
    return Repo()


def render_template(request: Request, template_name: str, **context):
    return TEMPLATES.TemplateResponse(request, template_name, {**context})
