from sqlmodel import SQLModel

# Give every index and constraint a predictable name. Alembic needs names to alter or
# drop constraints later (especially on SQLite, where it rebuilds tables to change them).
# This must run before the models below are defined.
SQLModel.metadata.naming_convention = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

# Import every table model here so SQLModel.metadata (Alembic, tests) sees them all.
from app.models.auth import PasswordResetToken, UserSession  # noqa: E402
from app.models.family import Family, FamilyInvitation, FamilyMember  # noqa: E402
from app.models.present import Present, PresentList, Purchase  # noqa: E402
from app.models.user import User  # noqa: E402

__all__ = [
    "Family",
    "FamilyInvitation",
    "FamilyMember",
    "PasswordResetToken",
    "Present",
    "PresentList",
    "Purchase",
    "User",
    "UserSession",
]
