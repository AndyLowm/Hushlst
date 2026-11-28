"""Small helpers shared by the routers."""

from fastapi import Request
from fastapi.responses import RedirectResponse
from pydantic import ValidationError

FRIENDLY_MESSAGES = {
    ("username", "string_pattern_mismatch"): "Usernames can only use letters, numbers, dots, dashes and underscores.",
    ("email", "value_error"): "That doesn't look like a valid email address.",
    # CleanStr fields report too_short/too_long rather than string_too_short/string_too_long
    ("name", "too_short"): "Give your list a name.",
    ("name", "too_long"): "That name is too long. Keep it to 100 characters.",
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


def is_htmx(request: Request) -> bool:
    return request.headers.get("HX-Request") == "true"
