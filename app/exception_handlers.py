"""What visitors see when a custom exception reaches the top of the app.

Routes only catch one themselves when they need their own response, such as re-rendering a form.
"""

from fastapi import FastAPI, Request
from fastapi.responses import Response

from app.dependencies.auth import LoginRequired
from app.dependencies.templates import templates
from app.routers.helpers import is_htmx, redirect
from app.services.password_reset import InvalidResetToken
from app.services.present_lists import ListNotFound


def redirect_to_login(request: Request, exc: LoginRequired) -> Response:
    if is_htmx(request):
        # A normal redirect would put the login page inside part of the current page
        return Response(status_code=401, headers={"HX-Redirect": "/login"})
    return redirect("/login")


def show_invalid_reset_link(request: Request, exc: InvalidResetToken) -> Response:
    return templates.TemplateResponse(request, "auth/reset_invalid.html", status_code=400)


def show_list_not_found(request: Request, exc: ListNotFound) -> Response:
    if is_htmx(request):
        # Their page is out of date, for example the list was deleted in another tab
        return Response(status_code=404, headers={"HX-Refresh": "true"})
    return templates.TemplateResponse(request, "lists/not_found.html", status_code=404)


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(LoginRequired, redirect_to_login)
    app.add_exception_handler(InvalidResetToken, show_invalid_reset_link)
    app.add_exception_handler(ListNotFound, show_list_not_found)
