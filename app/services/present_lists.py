"""Present lists, as seen by their owner.

Nothing here may load purchases: owners must never learn what's been bought for them.
"""

from typing import NamedTuple

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, delete, func, select

from app.models import Present, PresentList, User
from app.schema.present import PresentListCreate


class ListNameTaken(Exception):
    """The owner already has a list with this name (ignoring case)."""


class ListNotFound(Exception):
    """No such list, or it belongs to someone else. Callers can't tell which."""


class ListWithCount(NamedTuple):
    present_list: PresentList
    present_count: int


def get_lists_with_counts(session: Session, owner: User) -> list[ListWithCount]:
    """The owner's lists, newest first, with how many presents each one has."""
    statement = (
        select(PresentList, func.count(Present.id))
        .join(Present, Present.present_list_id == PresentList.id, isouter=True)
        .where(PresentList.owner_id == owner.id)
        .group_by(PresentList.id)
        .order_by(PresentList.created_at.desc(), PresentList.id.desc())
    )
    return [ListWithCount(present_list, count) for present_list, count in session.exec(statement)]


def create_list(session: Session, owner: User, data: PresentListCreate) -> PresentList:
    taken = session.exec(
        select(PresentList.id).where(
            PresentList.owner_id == owner.id,
            func.lower(PresentList.name) == func.lower(data.name),
        )
    ).first()
    if taken is not None:
        raise ListNameTaken

    present_list = PresentList(owner_id=owner.id, name=data.name)
    session.add(present_list)
    try:
        session.flush()
    except IntegrityError:
        # Two requests raced past the check above; the unique index caught it.
        raise ListNameTaken from None
    return present_list


def delete_list(session: Session, owner: User, list_id: int) -> str:
    """Delete one of the owner's lists and everything on it. Returns its name.

    One DELETE, so there's nothing to lock: of two requests at once, only one finds the row.
    The database cascades to presents and purchases. session.delete() would load the purchases.
    """
    statement = (
        delete(PresentList)
        .where(PresentList.id == list_id, PresentList.owner_id == owner.id)
        .returning(PresentList.name)
    )
    name = session.exec(statement).scalar_one_or_none()
    if name is None:
        raise ListNotFound
    return name
