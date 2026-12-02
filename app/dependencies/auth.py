"""Who is logged in? Routes declare CurrentUserDep (must be logged in) or OptionalUserDep."""

from typing import Annotated

from fastapi import Depends, Request, Response

from app.dependencies.config import settings
from app.dependencies.database import SessionDep
from app.models import User
from app.services.auth import SESSION_LIFETIME, get_user_for_session_token

SESSION_COOKIE = "hushlst_session"


class LoginRequired(Exception):
    """Raised for logged-out visitors on protected pages; app.exception_handlers turns it into a redirect."""


def get_optional_user(request: Request, session: SessionDep) -> User | None:
    raw_token = request.cookies.get(SESSION_COOKIE)
    if not raw_token:
        return None
    return get_user_for_session_token(session, raw_token)


OptionalUserDep = Annotated[User | None, Depends(get_optional_user)]


def get_current_user(user: OptionalUserDep) -> User:
    if user is None:
        raise LoginRequired
    return user


CurrentUserDep = Annotated[User, Depends(get_current_user)]


class AdminRequired(Exception):
    """A logged-in user who isn't the admin opened an admin page; app.exception_handlers shows not found."""


def get_admin_user(user: CurrentUserDep) -> User:
    if not user.is_admin:
        raise AdminRequired
    return user


AdminUserDep = Annotated[User, Depends(get_admin_user)]


def set_session_cookie(response: Response, raw_token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        raw_token,
        max_age=int(SESSION_LIFETIME.total_seconds()),
        httponly=True,  # JavaScript can't read it
        samesite="lax",  # not sent on cross-site form posts
        secure=settings.is_production,  # HTTPS only in production
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, httponly=True, samesite="lax", secure=settings.is_production)
