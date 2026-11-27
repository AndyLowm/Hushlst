from datetime import UTC, datetime
from decimal import Decimal
from typing import Optional

from sqlalchemy import DateTime, Index, func
from sqlmodel import Field, Relationship, SQLModel


class PresentList(SQLModel, table=True):
    __tablename__ = "present_list"

    id: int | None = Field(default=None, primary_key=True)
    owner_id: int = Field(foreign_key="user.id", ondelete="CASCADE", index=True)
    name: str = Field(max_length=100)  # stored as typed; uniqueness is case-insensitive (see index below)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_type=DateTime(timezone=True))

    presents: list["Present"] = Relationship(back_populates="present_list", cascade_delete=True)


# One owner can't have two lists whose names differ only by case.
Index(
    "uq_present_list_owner_lower_name",
    PresentList.owner_id,
    func.lower(PresentList.name),
    unique=True,
)


class Present(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    present_list_id: int = Field(foreign_key="present_list.id", ondelete="CASCADE", index=True)
    name: str = Field(max_length=200)
    notes: str | None = None
    url: str | None = Field(default=None, max_length=2048)
    price: Decimal | None = Field(default=None, max_digits=10, decimal_places=2)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_type=DateTime(timezone=True))

    present_list: PresentList = Relationship(back_populates="presents")
    # Never load this when the list owner is viewing their own list.
    purchase: Optional["Purchase"] = Relationship(
        back_populates="present", cascade_delete=True, sa_relationship_kwargs={"uselist": False}
    )


class Purchase(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    present_id: int = Field(foreign_key="present.id", ondelete="CASCADE", unique=True)
    bought_by_id: int = Field(foreign_key="user.id", ondelete="CASCADE", index=True)
    bought_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_type=DateTime(timezone=True))

    present: Present = Relationship(back_populates="purchase")
