from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.dependencies.auth import OptionalUserDep
from app.dependencies.database import SessionDep
from app.dependencies.templates import templates
from app.routers.helpers import home_context

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
def home(request: Request, session: SessionDep, user: OptionalUserDep):
    if user is None:
        return templates.TemplateResponse(request, "home.html")
    return templates.TemplateResponse(request, "lists/index.html", home_context(session, user))
