from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.dependencies.auth import AdminUserDep
from app.dependencies.database import SessionDep
from app.dependencies.templates import templates
from app.services.admin import NEW_USER_WINDOW, get_app_stats

router = APIRouter()


@router.get("/admin", response_class=HTMLResponse)
def admin_home(request: Request, session: SessionDep, user: AdminUserDep):
    return templates.TemplateResponse(
        request,
        "admin/index.html",
        {"user": user, "stats": get_app_stats(session), "new_user_days": NEW_USER_WINDOW.days},
    )
