"""Presents on a list, as seen by the list's owner.

Nothing here may load purchases: owners must never learn what's been bought for them.
"""

from sqlmodel import Session, func, select

from app.models import Present, User
from app.schema.present import PresentCreate
from app.services.present_lists import lock_list


class PresentExists(Exception):
    """The list already has a present with this name (ignoring case)."""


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
