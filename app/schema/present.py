from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from app.schema.types import CleanStr, StrippedStr


class PresentListCreate(BaseModel):
    name: Annotated[CleanStr, StringConstraints(min_length=1, max_length=100)]


class PresentCreate(BaseModel):
    name: Annotated[CleanStr, StringConstraints(min_length=1, max_length=200)]
    notes: StrippedStr | None = None
    url: Annotated[CleanStr, StringConstraints(max_length=2048)] | None = None
    price: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
