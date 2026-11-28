"""Reusable annotated types that normalise input using app.utils."""

from typing import Annotated, Any

from pydantic import BeforeValidator, EmailStr, StringConstraints

from app.utils import collapse_whitespace, normalise_email, normalise_identifier


def _if_str(fn):
    def wrapper(value: Any) -> Any:
        return fn(value) if isinstance(value, str) else value

    return wrapper


def _strip(value: str) -> str:
    return value.strip()


Username = Annotated[
    str,
    BeforeValidator(_if_str(normalise_identifier)),
    StringConstraints(min_length=3, max_length=32, pattern=r"^[\w.-]+$"),
]
Email = Annotated[EmailStr, BeforeValidator(_if_str(normalise_email))]
CleanStr = Annotated[str, BeforeValidator(_if_str(collapse_whitespace))]
PersonName = Annotated[CleanStr, StringConstraints(min_length=1, max_length=50)]
# For multi-line text such as notes: trim the ends but keep internal line breaks.
StrippedStr = Annotated[str, BeforeValidator(_if_str(_strip))]
Password = Annotated[str, StringConstraints(min_length=8, max_length=128)]
