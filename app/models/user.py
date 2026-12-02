from datetime import UTC, datetime

from sqlalchemy import DateTime, false
from sqlmodel import Field, SQLModel


class User(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    username: str = Field(max_length=32, unique=True, index=True)  # stored normalised (lowercase)
    email: str = Field(max_length=320, unique=True, index=True)  # stored normalised (lowercase)
    password_hash: str
    first_name: str = Field(max_length=50)
    last_name: str | None = Field(default=None, max_length=50)
    nickname: str | None = Field(default=None, max_length=50)
    # The app's owner, made with app.scripts.create_admin. Sign-up never sets it.
    is_admin: bool = Field(default=False, sa_column_kwargs={"server_default": false()})
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_type=DateTime(timezone=True))

    @property
    def display_name(self) -> str:
        if self.nickname:
            return self.nickname
        return " ".join(part for part in (self.first_name, self.last_name) if part)
