from typing import Annotated

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse
from pydantic import ValidationError

from app.dependencies.auth import CurrentUserDep
from app.dependencies.database import SessionDep
from app.dependencies.templates import templates
from app.routers.helpers import PRESENT_MESSAGES, form_errors, is_htmx, redirect
from app.schema.present import PresentCreate
from app.services.present_lists import get_list, get_lists_with_counts
from app.services.presents import PresentExists, add_present_to_list

router = APIRouter()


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
        """htmx gets just the inside of the modal; without JavaScript it's the whole page."""
        context = {
            "user": user,
            "present_list": get_list(session, user, list_id),
            "form_list_id": list_id,
            "values": {"name": name, "notes": notes, "url": url, "price": price},
            "errors": errors,
        }
        if is_htmx(request):
            template = "lists/_list_body.html"
        else:
            template = "lists/index.html"
            context["lists"] = get_lists_with_counts(session, user)
        return templates.TemplateResponse(request, template, context, status_code=400)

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
