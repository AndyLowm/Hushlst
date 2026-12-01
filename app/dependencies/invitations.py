"""The cookie that remembers an invitation while its visitor logs in or signs up."""

from typing import Annotated

from fastapi import Cookie, Request, Response

from app.dependencies.config import settings

INVITATION_COOKIE = "hushlst_invitation"
# Long enough to sign up, short enough that the next person on a shared browser isn't offered it
INVITATION_COOKIE_SECONDS = 60 * 60

InvitationCookieDep = Annotated[str | None, Cookie(alias=INVITATION_COOKIE)]


def set_invitation_cookie(response: Response, raw_token: str) -> None:
    response.set_cookie(
        INVITATION_COOKIE,
        raw_token,
        max_age=INVITATION_COOKIE_SECONDS,
        httponly=True,  # JavaScript can't read it
        samesite="lax",  # strict could lose it when arriving from a chat or email link
        secure=settings.is_production,  # HTTPS only in production
    )


def clear_invitation_cookie(response: Response) -> None:
    response.delete_cookie(INVITATION_COOKIE, httponly=True, samesite="lax", secure=settings.is_production)


def after_login_url(request: Request) -> str:
    """Where to go once logged in: back to the invitation that sent them here, or home."""
    return "/invite" if request.cookies.get(INVITATION_COOKIE) else "/"
