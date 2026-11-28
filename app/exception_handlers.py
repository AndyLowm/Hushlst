"""What visitors see when a custom exception reaches the top of the app.

Routes only catch one themselves when they need their own response, such as re-rendering a form.
"""

from fastapi import FastAPI, Request
from fastapi.responses import Response

from app.dependencies.auth import LoginRequired
from app.dependencies.templates import templates
from app.routers.helpers import is_htmx, redirect
from app.services.password_reset import InvalidResetToken


def redirect_to_login(request: Request, exc: LoginRequired) -> Response:
    if is_htmx(request):
        # A normal redirect would put the login page inside part of the current page
        return Response(status_code=401, headers={"HX-Redirect": "/login"})
    return redirect("/login")


def show_invalid_reset_link(request: Request, exc: InvalidResetToken) -> Response:
    return templates.TemplateResponse(request, "auth/reset_invalid.html", status_code=400)


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(LoginRequired, redirect_to_login)
    app.add_exception_handler(InvalidResetToken, show_invalid_reset_link)
