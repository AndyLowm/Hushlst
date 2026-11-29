from typing import Annotated

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse
from pydantic import ValidationError

from app.dependencies.auth import CurrentUserDep
from app.dependencies.database import SessionDep
from app.dependencies.templates import templates
from app.routers.helpers import form_errors, is_htmx, redirect, show_list_screen
from app.schema.present import PresentListCreate
from app.services.present_lists import ListNameTaken, create_list, delete_list, get_lists_with_counts

router = APIRouter()


@router.post("/lists", response_class=HTMLResponse)
def add_list(request: Request, session: SessionDep, user: CurrentUserDep, name: Annotated[str, Form()] = ""):
    def show_lists(status_code: int = 200, **context):
        """htmx gets just the lists section; without JavaScript it's the whole page."""
        template = "lists/_my_lists.html" if is_htmx(request) else "lists/index.html"
        context |= {"user": user, "lists": get_lists_with_counts(session, user), "focus_name": True}
        return templates.TemplateResponse(request, template, context, status_code=status_code)

    try:
        present_list = create_list(session, user, PresentListCreate(name=name))
    except ValidationError as exc:
        return show_lists(400, name=name, error=form_errors(exc)["name"])
    except ListNameTaken:
        session.rollback()
        return show_lists(400, name=name, error="You already have a list with that name.")
    session.commit()

    if is_htmx(request):
        return show_lists(added=present_list.name)
    return redirect("/")


@router.get("/lists/{list_id}", response_class=HTMLResponse)
def show_list(request: Request, session: SessionDep, user: CurrentUserDep, list_id: int):
    return show_list_screen(request, session, user, list_id, "lists/_list_body.html")


@router.post("/lists/{list_id}/delete", response_class=HTMLResponse)
def remove_list(request: Request, session: SessionDep, user: CurrentUserDep, list_id: int):
    name = delete_list(session, user, list_id)  # raises ListNotFound, handled in app.exception_handlers
    session.commit()

    if is_htmx(request):
        return templates.TemplateResponse(
            request,
            "lists/_my_lists.html",
            {"user": user, "lists": get_lists_with_counts(session, user), "deleted": name},
        )
    return redirect("/")
