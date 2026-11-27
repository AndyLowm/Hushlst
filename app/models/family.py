from datetime import UTC, datetime

from sqlmodel import Field, SQLModel


class Family(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(max_length=100)
    owner_id: int = Field(foreign_key="user.id", ondelete="CASCADE", index=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class FamilyMember(SQLModel, table=True):
    """Link table: one row per (family, user). The family owner gets a row too."""

    __tablename__ = "family_member"

    family_id: int = Field(foreign_key="family.id", ondelete="CASCADE", primary_key=True)
    user_id: int = Field(foreign_key="user.id", ondelete="CASCADE", primary_key=True, index=True)
    joined_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
