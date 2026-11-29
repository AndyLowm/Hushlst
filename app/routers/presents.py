from typing import Annotated

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse
from pydantic import ValidationError
from sqlmodel import Session

from app.dependencies.auth import CurrentUserDep
from app.dependencies.database import SessionDep
from app.dependencies.templates import templates
from app.models import User
from app.routers.helpers import PRESENT_MESSAGES, form_errors, is_htmx, redirect, show_list_screen
from app.schema.present import PresentCreate
from app.services.present_lists import get_list
from app.services.presents import PresentExists, add_present_to_list, get_present

router = APIRouter()


@router.get("/add_present/{list_id}", response_class=HTMLResponse)
def show_add_present(request: Request, session: SessionDep, user: CurrentUserDep, list_id: int):
    return show_list_screen(request, session, user, list_id, "lists/_present_add.html", values={}, errors={})


@router.post("/add_present/{list_id}", response_class=HTMLResponse)
def add_present(
    request: Request,
    session: SessionDep,
    user: CurrentUserDep,
    list_id: int,
    name: Annotated[str, Form()] = "",
    notes: Annotated[str, Form()] = "",
    url: Annotated[str, Form()] = "",
    price: Annotated[str, Form()] = "",
):
    def show_form_again(errors: dict[str, str]):
        values = {"name": name, "notes": notes, "url": url, "price": price}
        return show_list_screen(
            request, session, user, list_id, "lists/_present_add.html", 400, values=values, errors=errors
        )

    try:
        data = PresentCreate(
            name=name,
            notes=notes.strip() or None,
            url=url.strip() or None,
            price=price.strip() or None,
        )
    except ValidationError as exc:
        return show_form_again(form_errors(exc, PRESENT_MESSAGES))

    try:
        present = add_present_to_list(session, user, list_id, data)
    except PresentExists:
        return show_form_again({"name": "That's already on this list."})
    session.commit()

    if is_htmx(request):
        return templates.TemplateResponse(
            request,
            "lists/_present_added.html",
            {"user": user, "present_list": get_list(session, user, list_id), "added_present": present.name},
        )
    return redirect("/")


def show_present_screen(
    request: Request, session: Session, user: User, list_id: int, present_id: int, editing: bool
):
    present = get_present(session, user, list_id, present_id)  # raises PresentNotFound, handled in app.exception_handlers
    values = {
        "name": present.name,
        "notes": present.notes,
        "url": present.url,
        "price": "" if present.price is None else f"{present.price:.2f}",
    }
    return show_list_screen(
        request,
        session,
        user,
        list_id,
        "lists/_present.html",
        present=present,
        editing=editing,
        values=values,
        errors={},
    )


@router.get("/lists/{list_id}/presents/{present_id}", response_class=HTMLResponse)
def show_present(request: Request, session: SessionDep, user: CurrentUserDep, list_id: int, present_id: int):
    return show_present_screen(request, session, user, list_id, present_id, editing=False)


@router.get("/lists/{list_id}/presents/{present_id}/edit", response_class=HTMLResponse)
def show_edit_present(request: Request, session: SessionDep, user: CurrentUserDep, list_id: int, present_id: int):
    return show_present_screen(request, session, user, list_id, present_id, editing=True)
