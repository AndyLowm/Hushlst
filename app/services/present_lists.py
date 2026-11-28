"""Present lists, as seen by their owner.

Nothing here may load purchases: owners must never learn what's been bought for them.
"""

from typing import NamedTuple

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, func, select

from app.models import Present, PresentList, User
from app.schema.present import PresentListCreate


class ListNameTaken(Exception):
    """The owner already has a list with this name (ignoring case)."""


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
