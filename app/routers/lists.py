from typing import Annotated

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse
from pydantic import ValidationError

from app.dependencies.auth import CurrentUserDep
from app.dependencies.database import SessionDep
from app.routers.helpers import form_errors, home_context, is_htmx, list_context, redirect, render
from app.schema.present import PresentListCreate
from app.services.present_lists import ListNameTaken, create_list, delete_list, get_lists_with_counts

router = APIRouter()


@router.post("/lists", response_class=HTMLResponse)
def add_list(request: Request, session: SessionDep, user: CurrentUserDep, name: Annotated[str, Form()] = ""):
    error = None
    try:
        present_list = create_list(session, user, PresentListCreate(name=name))
    except ValidationError as exc:
        error = form_errors(exc)["name"]
    except ListNameTaken:
        session.rollback()
        error = "You already have a list with that name."

    if error:
        context = {"lists": get_lists_with_counts(session, user), "name": name, "error": error, "focus_name": True}
        return render(
            request,
            "lists/_my_lists.html",
            context,
            page="lists/index.html",
            page_context=lambda: home_context(session, user),
            status_code=400,
        )
    session.commit()

    if is_htmx(request):
        context = {"lists": get_lists_with_counts(session, user), "added": present_list.name, "focus_name": True}
        return render(
            request,
            "lists/_my_lists.html",
            context,
            page="lists/index.html",
            page_context=lambda: home_context(session, user),
        )
    return redirect("/")


@router.get("/lists/{list_id}", response_class=HTMLResponse)
def show_list(request: Request, session: SessionDep, user: CurrentUserDep, list_id: int):
    context = list_context(session, user, list_id)
    return render(
        request,
        "lists/_list_body.html",
        context,
        page="lists/index.html",
        page_context=lambda: home_context(session, user),
    )


@router.post("/lists/{list_id}/delete", response_class=HTMLResponse)
def remove_list(request: Request, session: SessionDep, user: CurrentUserDep, list_id: int):
    name = delete_list(session, user, list_id)  # raises ListNotFound, handled in app.exception_handlers
    session.commit()

    if is_htmx(request):
        context = {"lists": get_lists_with_counts(session, user), "deleted": name}
        return render(
            request,
            "lists/_my_lists.html",
            context,
            page="lists/index.html",
            page_context=lambda: home_context(session, user),
        )
    return redirect("/")
