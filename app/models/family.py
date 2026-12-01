from datetime import UTC, datetime

from sqlalchemy import DateTime, Index, func
from sqlmodel import Field, SQLModel


class Family(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(max_length=100)
    owner_id: int = Field(foreign_key="user.id", ondelete="CASCADE", index=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_type=DateTime(timezone=True))


# One owner can't have two families whose names differ only by case.
Index(
    "uq_family_owner_lower_name",
    Family.owner_id,
    func.lower(Family.name),
    unique=True,
)


class FamilyMember(SQLModel, table=True):
    """Link table: one row per (family, user). The family owner gets a row too."""

    __tablename__ = "family_member"

    family_id: int = Field(foreign_key="family.id", ondelete="CASCADE", primary_key=True)
    user_id: int = Field(foreign_key="user.id", ondelete="CASCADE", primary_key=True, index=True)
    joined_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_type=DateTime(timezone=True))


class FamilyInvitation(SQLModel, table=True):
    """A link anyone can use to join a family until it expires. Only the token's hash is stored."""

    __tablename__ = "family_invitation"

    id: int | None = Field(default=None, primary_key=True)
    family_id: int = Field(foreign_key="family.id", ondelete="CASCADE", index=True)
    token_hash: str = Field(max_length=64, unique=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_type=DateTime(timezone=True))
    expires_at: datetime = Field(sa_type=DateTime(timezone=True))
