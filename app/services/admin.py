"""Numbers about the whole app, for the admin's screen. Only counts: nothing about who bought what."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import distinct, func
from sqlmodel import Session, select

from app.models import Family, FamilyInvitation, FamilyMember, Present, PresentList, Purchase, User, UserSession

NEW_USER_WINDOW = timedelta(days=7)


@dataclass(frozen=True)
class AppStats:
    users: int
    new_users: int  # joined within NEW_USER_WINDOW
    lists: int
    presents: int
    presents_bought: int
    families: int
    people_in_families: int
    logged_in_users: int  # users with a session that hasn't expired
    working_invitations: int


def get_app_stats(session: Session) -> AppStats:
    """Every count in one query."""
    now = datetime.now(UTC)

    def count(column, *where):
        return select(func.count(column)).where(*where).scalar_subquery()

    row = session.exec(
        select(
            count(User.id),
            count(User.id, User.created_at > now - NEW_USER_WINDOW),
            count(PresentList.id),
            count(Present.id),
            count(Purchase.id),
            count(Family.id),
            count(distinct(FamilyMember.user_id)),
            count(distinct(UserSession.user_id), UserSession.expires_at > now),
            count(FamilyInvitation.id, FamilyInvitation.expires_at > now),
        )
    ).one()
    return AppStats(*row)
