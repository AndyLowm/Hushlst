from typing import Annotated

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse
from pydantic import ValidationError

from app.dependencies.auth import CurrentUserDep
from app.dependencies.database import SessionDep
from app.models import Present
from app.routers.helpers import PRESENT_MESSAGES, form_errors, home_context, is_htmx, list_context, redirect, render
from app.schema.present import PresentCreate
from app.services.present_lists import get_list
from app.services.presents import PresentExists, add_present_to_list, delete_present, get_present, update_present

router = APIRouter()


def present_values(present: Present) -> dict[str, str | None]:
    """A saved present as form values."""
    return {
        "name": present.name,
        "notes": present.notes,
        "url": present.url,
        "price": "" if present.price is None else f"{present.price:.2f}",
    }


@router.get("/add_present/{list_id}", response_class=HTMLResponse)
def show_add_present(request: Request, session: SessionDep, user: CurrentUserDep, list_id: int):
    context = list_context(session, user, list_id) | {"values": {}, "errors": {}}
    return render(
        request,
        "lists/_present_add.html",
        context,
        page="lists/index.html",
        page_context=lambda: home_context(session, user),
    )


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
    values = {"name": name, "notes": notes, "url": url, "price": price}
    errors = {}
    try:
        data = PresentCreate(
            name=name,
            notes=notes.strip() or None,
            url=url.strip() or None,
            price=price.strip() or None,
        )
        present = add_present_to_list(session, user, list_id, data)
    except ValidationError as exc:
        errors = form_errors(exc, PRESENT_MESSAGES)
    except PresentExists:
        errors = {"name": "That's already on this list."}

    if errors:
        context = list_context(session, user, list_id) | {"values": values, "errors": errors}
        return render(
            request,
            "lists/_present_add.html",
            context,
            page="lists/index.html",
            page_context=lambda: home_context(session, user),
            status_code=400,
        )
    session.commit()

    if is_htmx(request):
        # No open_list_id: it would put focus on the add link instead of the "Added" message
        context = {"user": user, "present_list": get_list(session, user, list_id), "added_present": present.name}
        return render(
            request,
            "lists/_list_changed.html",
            context,
            page="lists/index.html",
            page_context=lambda: home_context(session, user),
        )
    return redirect("/")


@router.get("/lists/{list_id}/presents/{present_id}", response_class=HTMLResponse)
def show_present(request: Request, session: SessionDep, user: CurrentUserDep, list_id: int, present_id: int):
    present = get_present(session, user, list_id, present_id)  # raises PresentNotFound, handled in app.exception_handlers
    context = list_context(session, user, list_id) | {
        "present": present,
        "editing": False,
        "values": present_values(present),
        "errors": {},
    }
    return render(
        request,
        "lists/_present.html",
        context,
        page="lists/index.html",
        page_context=lambda: home_context(session, user),
    )


@router.get("/lists/{list_id}/presents/{present_id}/edit", response_class=HTMLResponse)
def show_edit_present(request: Request, session: SessionDep, user: CurrentUserDep, list_id: int, present_id: int):
    present = get_present(session, user, list_id, present_id)
    context = list_context(session, user, list_id) | {
        "present": present,
        "editing": True,
        "values": present_values(present),
        "errors": {},
    }
    return render(
        request,
        "lists/_present.html",
        context,
        page="lists/index.html",
        page_context=lambda: home_context(session, user),
    )


@router.post("/lists/{list_id}/presents/{present_id}/edit", response_class=HTMLResponse)
def edit_present(
    request: Request,
    list_id: int,
    present_id: int,
    session: SessionDep,
    user: CurrentUserDep,
    name: Annotated[str, Form()] = "",
    url: Annotated[str, Form()] = "",
    notes: Annotated[str, Form()] = "",
    price: Annotated[str, Form()] = "",
):
    values = {"name": name, "notes": notes, "url": url, "price": price}
    errors = {}
    try:
        data = PresentCreate(
            name=name,
            notes=notes.strip() or None,
            url=url.strip() or None,
            price=price.strip() or None,
        )
        present = update_present(session, user, list_id, present_id, data)
    except ValidationError as exc:
        errors = form_errors(exc, PRESENT_MESSAGES)
    except PresentExists:
        errors = {"name": "That's already on this list."}

    if errors:
        present = get_present(session, user, list_id, present_id)
        context = list_context(session, user, list_id) | {
            "present": present,
            "editing": True,
            "values": values,
            "errors": errors,
        }
        return render(
            request,
            "lists/_present.html",
            context,
            page="lists/index.html",
            page_context=lambda: home_context(session, user),
            status_code=400,
        )
    session.commit()

    if is_htmx(request):
        context = list_context(session, user, list_id) | {
            "present": present,
            "editing": False,
            "values": present_values(present),
            "errors": {},
        }
        return render(
            request,
            "lists/_present.html",
            context,
            page="lists/index.html",
            page_context=lambda: home_context(session, user),
        )
    return redirect(f"/lists/{list_id}/presents/{present_id}")


@router.post("/lists/{list_id}/presents/{present_id}/delete", response_class=HTMLResponse)
def remove_present(request: Request, session: SessionDep, user: CurrentUserDep, list_id: int, present_id: int):
    name = delete_present(session, user, list_id, present_id)
    session.commit()

    if is_htmx(request):
        # No open_list_id: it would put focus on the add link instead of the "Deleted" message
        context = {"user": user, "present_list": get_list(session, user, list_id), "deleted_present": name}
        return render(
            request,
            "lists/_list_changed.html",
            context,
            page="lists/index.html",
            page_context=lambda: home_context(session, user),
        )
    return redirect(f"/lists/{list_id}")
