from pydantic import BaseModel, Field

from app.schema.types import Email, PersonName, Username


class UserCreate(BaseModel):
    username: Username
    email: Email
    password: str = Field(min_length=8, max_length=128)
    first_name: PersonName
    last_name: PersonName | None = None
    nickname: PersonName | None = None
