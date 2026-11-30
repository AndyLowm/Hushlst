"""Present lists, as seen by their owner. Family members also see them, through app.routers.families.

Nothing here may load purchases: owners must never learn what's been bought for them.
Those are in app.services.purchases.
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


def get_list(session: Session, owner: User, list_id: int) -> PresentList:
    present_list = session.exec(_owned_list(owner, list_id)).first()
    if present_list is None:
        raise ListNotFound
    return present_list


def lock_list(session: Session, owner: User, list_id: int) -> PresentList:
    """Lock the list's row until the route commits or rolls back (Postgres only; SQLite ignores it)."""
    statement = (
        _owned_list(owner, list_id)
        .with_for_update()
        .execution_options(populate_existing=True)  # read what's in the database now, not what we loaded earlier
    )
    present_list = session.exec(statement).first()
    if present_list is None:
        raise ListNotFound
    return present_list


def _owned_list(owner: User, list_id: int):
    return select(PresentList).where(PresentList.id == list_id, PresentList.owner_id == owner.id)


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
