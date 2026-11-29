"""Presents on a list, as seen by the list's owner.

Nothing here may load purchases: owners must never learn what's been bought for them.
"""

from sqlmodel import Session, func, select

from app.models import Present, PresentList, User
from app.schema.present import PresentCreate
from app.services.present_lists import lock_list


class PresentExists(Exception):
    """The list already has a present with this name (ignoring case)."""


class PresentNotFound(Exception):
    """No such present on that list, or the list belongs to someone else. Callers can't tell which."""


def get_present(session: Session, owner: User, list_id: int, present_id: int) -> Present:
    present = session.exec(
        select(Present)
        .join(PresentList, PresentList.id == Present.present_list_id)
        .where(Present.id == present_id, PresentList.id == list_id, PresentList.owner_id == owner.id)
    ).first()
    if present is None:
        raise PresentNotFound
    return present


def add_present_to_list(session: Session, user: User, list_id: int, data: PresentCreate) -> Present:
    """Check the list is theirs and the present isn't already on it, then add it.

    No unique constraint backs up the duplicate check, so the lock makes adds to one list take turns.
    """
    present_list = lock_list(session, user, list_id)
    existing = session.exec(
        select(Present.id).where(
            Present.present_list_id == present_list.id,
            func.lower(Present.name) == func.lower(data.name),
        )
    ).first()
    if existing is not None:
        raise PresentExists

    present = Present(present_list_id=present_list.id, **data.model_dump())
    session.add(present)
    session.flush()
    return present
