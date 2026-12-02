from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse
from pydantic import ValidationError

from app.dependencies.auth import (
    SESSION_COOKIE,
    OptionalUserDep,
    clear_session_cookie,
    set_session_cookie,
)
from app.dependencies.database import SessionDep
from app.dependencies.invitations import (
    InvitationCookieDep,
    after_login_url,
    clear_invitation_cookie,
    require_signup_invitation,
)
from app.dependencies.templates import templates
from app.routers.helpers import form_errors, redirect
from app.schema.user import PasswordResetForm, UserCreate
from app.services.auth import RegistrationError, authenticate, create_session, delete_session, register_user
from app.services.password_reset import get_valid_reset_token, reset_password

router = APIRouter()


@router.get("/signup", response_class=HTMLResponse)
def signup_page(
    request: Request, session: SessionDep, user: OptionalUserDep, invitation_token: InvitationCookieDep = None
):
    if user:
        return redirect(after_login_url(request))
    # Checked here rather than as a route dependency, so logged-in users are redirected first
    require_signup_invitation(session, invitation_token)
    return templates.TemplateResponse(request, "auth/signup.html", {"values": {}, "errors": {}})


# Checked again on submit: the link may have expired since the page loaded, or the page was skipped
@router.post("/signup", response_class=HTMLResponse, dependencies=[Depends(require_signup_invitation)])
def signup(
    request: Request,
    session: SessionDep,
    username: Annotated[str, Form()],
    email: Annotated[str, Form()],
    password: Annotated[str, Form()],
    first_name: Annotated[str, Form()],
    last_name: Annotated[str, Form()] = "",
    nickname: Annotated[str, Form()] = "",
):
    values = {"username": username, "email": email, "first_name": first_name, "last_name": last_name, "nickname": nickname}

    def show_errors(errors: dict[str, str]):
        return templates.TemplateResponse(
            request, "auth/signup.html", {"values": values, "errors": errors}, status_code=400
        )

    try:
        data = UserCreate(
            username=username,
            email=email,
            password=password,
            first_name=first_name,
            last_name=last_name.strip() or None,
            nickname=nickname.strip() or None,
        )
    except ValidationError as exc:
        return show_errors(form_errors(exc))

    try:
        user = register_user(session, data)
    except RegistrationError as exc:
        session.rollback()
        return show_errors({exc.field: exc.message})
    raw_token = create_session(session, user)
    session.commit()  # the account and its login session together

    response = redirect(after_login_url(request))
    set_session_cookie(response, raw_token)
    return response


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, user: OptionalUserDep, reset: bool = False):
    if user:
        return redirect(after_login_url(request))
    return templates.TemplateResponse(request, "auth/login.html", {"login": "", "error": None, "reset": reset})


@router.post("/login", response_class=HTMLResponse)
def login(
    request: Request,
    session: SessionDep,
    login: Annotated[str, Form()],
    password: Annotated[str, Form()],
):
    user = authenticate(session, login, password)
    if user is None:
        return templates.TemplateResponse(
            request,
            "auth/login.html",
            {"login": login, "error": "Incorrect username or password.", "reset": False},
            status_code=400,
        )
    raw_token = create_session(session, user)
    session.commit()

    response = redirect(after_login_url(request))
    set_session_cookie(response, raw_token)
    return response


@router.post("/logout")
def logout(request: Request, session: SessionDep):
    raw_token = request.cookies.get(SESSION_COOKIE)
    if raw_token:
        delete_session(session, raw_token)
        session.commit()
    response = redirect("/")
    clear_session_cookie(response)
    clear_invitation_cookie(response)  # so the next person on this browser isn't offered it
    return response


@router.get("/reset/{token}", response_class=HTMLResponse)
def reset_page(request: Request, session: SessionDep, token: str):
    get_valid_reset_token(session, token)  # raises InvalidResetToken, handled in app.exception_handlers
    return templates.TemplateResponse(request, "auth/reset_password.html", {"token": token, "error": None})


@router.post("/reset/{token}", response_class=HTMLResponse)
def reset(
    request: Request,
    session: SessionDep,
    token: str,
    password: Annotated[str, Form()],
    confirm_password: Annotated[str, Form()],
):
    def show_error(message: str):
        return templates.TemplateResponse(
            request, "auth/reset_password.html", {"token": token, "error": message}, status_code=400
        )

    if password != confirm_password:
        return show_error("The two passwords don't match.")
    try:
        data = PasswordResetForm(password=password)
    except ValidationError as exc:
        return show_error(form_errors(exc)["password"])

    reset_password(session, token, data.password)
    session.commit()

    response = redirect("/login?reset=1")
    clear_session_cookie(response)
    return response
