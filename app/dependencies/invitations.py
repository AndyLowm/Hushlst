"""The cookie that remembers an invitation while its visitor logs in or signs up."""

from typing import Annotated

from fastapi import Cookie, Request, Response

from app.dependencies.config import settings
from app.dependencies.database import SessionDep
from app.services.invitations import get_valid_invitation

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


class InvitationRequired(Exception):
    """Someone tried to sign up without an invitation. hushlst is invite-only."""


def require_signup_invitation(session: SessionDep, invitation_token: InvitationCookieDep = None) -> None:
    """Only people who opened a valid family invitation link can sign up.

    Raises InvitationRequired with no invitation cookie, and InvalidInvitation when its link has
    stopped working; both are handled in app.exception_handlers.
    """
    if not invitation_token:
        raise InvitationRequired
    get_valid_invitation(session, invitation_token)
