from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.dependencies.auth import CurrentUserDep
from app.dependencies.database import SessionDep
from app.dependencies.invitations import InvitationCookieDep, clear_invitation_cookie, set_invitation_cookie
from app.dependencies.templates import templates
from app.routers.helpers import redirect
from app.services.families import is_member
from app.services.invitations import (
    AlreadyMember,
    accept_invitation,
    get_invited_family,
    get_valid_invitation,
)

router = APIRouter()


def finish_invitation() -> RedirectResponse:
    """Home, with the invitation forgotten."""
    response = redirect("/")
    clear_invitation_cookie(response)
    return response


@router.get("/invite", response_class=HTMLResponse)
def show_invitation(
    request: Request, session: SessionDep, user: CurrentUserDep, invitation_token: InvitationCookieDep = None
):
    if not invitation_token:
        return redirect("/")
    # raises InvalidInvitation, handled in app.exception_handlers
    family, owner = get_invited_family(session, invitation_token)
    if is_member(session, user, family):
        return finish_invitation()
    return templates.TemplateResponse(
        request, "invitations/invite.html", {"user": user, "family": family, "owner": owner}
    )


@router.get("/invite/{token}")
def open_invitation(session: SessionDep, token: str):
    """Where invitation links go. Changes nothing in the database: chat apps open links to preview them."""
    get_valid_invitation(session, token)  # raises InvalidInvitation, handled in app.exception_handlers
    response = redirect("/invite")  # so the token doesn't stay in the address bar
    set_invitation_cookie(response, token)
    return response


@router.post("/invite/accept")
def accept(session: SessionDep, user: CurrentUserDep, invitation_token: InvitationCookieDep = None):
    if not invitation_token:
        return redirect("/")
    try:
        # raises InvalidInvitation, handled in app.exception_handlers
        accept_invitation(session, user, invitation_token)
    except AlreadyMember:
        return finish_invitation()  # such as a double click: they're in, so there's nothing to report
    session.commit()
    return finish_invitation()


@router.post("/invite/decline")
def decline():
    """Only forgets the invitation in this browser: the link still works if it's opened again."""
    return finish_invitation()
