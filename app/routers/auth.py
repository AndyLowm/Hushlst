from typing import Annotated

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError

from app.dependencies.auth import (
    SESSION_COOKIE,
    OptionalUserDep,
    clear_session_cookie,
    set_session_cookie,
)
from app.dependencies.database import SessionDep
from app.dependencies.templates import templates
from app.schema.user import PasswordResetForm, UserCreate
from app.services.auth import RegistrationError, authenticate, create_session, delete_session, register_user
from app.services.password_reset import InvalidResetToken, get_valid_reset_token, reset_password

router = APIRouter()

FRIENDLY_MESSAGES = {
    ("username", "string_pattern_mismatch"): "Usernames can only use letters, numbers, dots, dashes and underscores.",
    ("email", "value_error"): "That doesn't look like a valid email address.",
}


def form_errors(exc: ValidationError) -> dict[str, str]:
    """Turn Pydantic errors into one readable message per form field."""
    errors: dict[str, str] = {}
    for error in exc.errors():
        field = str(error["loc"][0])
        errors.setdefault(field, FRIENDLY_MESSAGES.get((field, error["type"]), error["msg"]))
    return errors


def redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)  # 303: follow up with a GET


@router.get("/", response_class=HTMLResponse)
def home(request: Request, user: OptionalUserDep):
    return templates.TemplateResponse(request, "home.html", {"user": user})


@router.get("/signup", response_class=HTMLResponse)
def signup_page(request: Request, user: OptionalUserDep):
    if user:
        return redirect("/")
    return templates.TemplateResponse(request, "auth/signup.html", {"values": {}, "errors": {}})


@router.post("/signup", response_class=HTMLResponse)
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
        return show_errors({exc.field: exc.message})

    response = redirect("/")
    set_session_cookie(response, create_session(session, user))
    return response


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, user: OptionalUserDep, reset: bool = False):
    if user:
        return redirect("/")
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
    response = redirect("/")
    set_session_cookie(response, create_session(session, user))
    return response


@router.post("/logout")
def logout(request: Request, session: SessionDep):
    raw_token = request.cookies.get(SESSION_COOKIE)
    if raw_token:
        delete_session(session, raw_token)
    response = redirect("/")
    clear_session_cookie(response)
    return response


@router.get("/reset/{token}", response_class=HTMLResponse)
def reset_page(request: Request, session: SessionDep, token: str):
    if get_valid_reset_token(session, token) is None:
        return templates.TemplateResponse(request, "auth/reset_invalid.html", status_code=400)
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

    try:
        reset_password(session, token, data.password)
    except InvalidResetToken:
        return templates.TemplateResponse(request, "auth/reset_invalid.html", status_code=400)
    response = redirect("/login?reset=1")
    clear_session_cookie(response)
    return response
