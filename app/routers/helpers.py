"""Small helpers shared by the routers."""

from collections.abc import Callable

from fastapi import Request
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlmodel import Session

from app.dependencies.templates import templates
from app.models import User
from app.services.families import get_families_with_counts, get_family, get_member
from app.services.present_lists import get_list, get_lists_with_counts
from app.services.purchases import get_buyers

FRIENDLY_MESSAGES = {
    ("username", "string_pattern_mismatch"): "Usernames can only use letters, numbers, dots, dashes and underscores.",
    ("email", "value_error"): "That doesn't look like a valid email address.",
    # CleanStr fields report too_short/too_long rather than string_too_short/string_too_long
    ("name", "too_short"): "Give your list a name.",
    ("name", "too_long"): "That name is too long. Keep it to 100 characters.",
}


FAMILY_MESSAGES = {
    ("name", "too_short"): "Give your family a name.",
    ("name", "too_long"): "That name is too long. Keep it to 100 characters.",
}


PRESENT_MESSAGES = {
    ("name", "too_short"): "Give the present a name.",
    ("name", "too_long"): "That name is too long. Keep it to 200 characters.",
    ("url", "too_long"): "That link is too long.",
    ("price", "decimal_parsing"): "Enter the price as a number, such as 12.50.",
    ("price", "finite_number"): "Enter the price as a number, such as 12.50.",
    ("price", "greater_than_equal"): "The price can't be less than zero.",
    ("price", "decimal_max_places"): "Prices can only have two decimal places.",
    ("price", "decimal_max_digits"): "That price is too big.",
    ("price", "decimal_whole_digits"): "That price is too big.",
}


def form_errors(
    exc: ValidationError, messages: dict[tuple[str, str], str] = FRIENDLY_MESSAGES
) -> dict[str, str]:
    """Turn Pydantic errors into one readable message per form field."""
    errors: dict[str, str] = {}
    for error in exc.errors():
        field = str(error["loc"][0])
        errors.setdefault(field, messages.get((field, error["type"]), error["msg"]))
    return errors


def redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url, status_code=303)  # 303: follow up with a GET


def is_htmx(request: Request) -> bool:
    return request.headers.get("HX-Request") == "true"


def render(
    request: Request,
    fragment: str,
    context: dict,
    *,
    page: str,
    page_context: Callable[[], dict],
    status_code: int = 200,
):
    """htmx gets just the fragment; without JavaScript it's the whole page.

    context is only what the fragment shows. page_context is called for the rest, only if the page needs it.
    """
    if is_htmx(request):
        return templates.TemplateResponse(request, fragment, context, status_code=status_code)
    # The page reads screen to know which fragment to show in an open modal
    return templates.TemplateResponse(
        request, page, page_context() | {"screen": fragment} | context, status_code=status_code
    )


def home_context(session: Session, user: User) -> dict:
    """What the whole home page needs. Not for fragments: it's the page_context for render()."""
    return {
        "user": user,
        "lists": get_lists_with_counts(session, user),
        "families": get_families_with_counts(session, user),
    }


def member_page_context(session: Session, user: User, member: User) -> dict:
    """The whole home page, with a family member's lists showing behind one of their modals."""
    return home_context(session, user) | {"member_lists": get_lists_with_counts(session, member)}


def list_context(session: Session, user: User, list_id: int) -> dict:
    """What every screen in a list's modal needs."""
    return {"user": user, "present_list": get_list(session, user, list_id), "open_list_id": list_id}


def member_list_context(session: Session, user: User, family_id: int, member_id: int, list_id: int) -> dict:
    """What a family member's list modal needs. Never for the list's owner."""
    family = get_family(session, user, family_id)
    member = get_member(session, user, family, member_id)
    present_list = get_list(session, member, list_id)  # raises ListNotFound if it isn't the member's
    return {
        "user": user,
        "open_family": family,
        "member": member,
        "open_member_list": present_list,
        "buyers": get_buyers(session, present_list),
    }
