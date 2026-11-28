from pydantic import BaseModel

from app.schema.types import Email, Password, PersonName, Username


class UserCreate(BaseModel):
    username: Username
    email: Email
    password: Password
    first_name: PersonName
    last_name: PersonName | None = None
    nickname: PersonName | None = None


class PasswordResetForm(BaseModel):
    password: Password
