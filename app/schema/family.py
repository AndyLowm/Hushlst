from typing import Annotated

from pydantic import BaseModel, StringConstraints

from app.schema.types import CleanStr


class FamilyCreate(BaseModel):
    name: Annotated[CleanStr, StringConstraints(min_length=1, max_length=100)]
