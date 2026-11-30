"""Presents on a list, as seen by the list's owner.

Nothing here may load purchases: owners must never learn what's been bought for them.
"""

from sqlmodel import Session, delete, func, select

from app.models import Present, PresentList, User
from app.schema.present import PresentCreate
from app.services.present_lists import ListNotFound, lock_list


class PresentExists(Exception):
    """The list already has a present with this name (ignoring case)."""


class PresentNotFound(Exception):
    """No such present on that list, or the list belongs to someone else. Callers can't tell which."""


def get_present(session: Session, owner: User, list_id: int, present_id: int) -> Present:
    present = session.exec(_owned_present(owner, list_id, present_id)).first()
    if present is None:
        raise PresentNotFound
    return present


def lock_present(session: Session, owner: User, list_id: int, present_id: int) -> Present:
    """Lock the present's row until the route commits or rolls back (Postgres only; SQLite ignores it).

    When locking the list too, lock the list first.
    """
    statement = (
        _owned_present(owner, list_id, present_id)
        .with_for_update(of=Present)  # not the list's row, which the query joins to
        .execution_options(populate_existing=True)  # read what's in the database now, not what we loaded earlier
    )
    present = session.exec(statement).first()
    if present is None:
        raise PresentNotFound
    return present


def _owned_present(owner: User, list_id: int, present_id: int):
    return (
        select(Present)
        .join(PresentList, PresentList.id == Present.present_list_id)
        .where(Present.id == present_id, PresentList.id == list_id, PresentList.owner_id == owner.id)
    )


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


def update_present(session: Session, user: User, list_id: int, present_id: int, data: PresentCreate) -> Present:
    """Check the present is on one of their lists and its new name isn't already on that list, then update it.

    No unique constraint backs up the duplicate check, so the lock makes adds and edits to one list take turns.
    Raises PresentNotFound if the list or present isn't theirs, and PresentExists if the name is taken.
    """
    try:
        locked_list = lock_list(session, user, list_id)
    except ListNotFound:
        raise PresentNotFound from None
    cur_present = lock_present(session, user, list_id, present_id)  # deletes lock only the present, not the list
    for p in locked_list.presents:
        if p.id == cur_present.id:
            continue
        if p.name.lower() == data.name.lower():
            raise PresentExists
    cur_present.sqlmodel_update(data.model_dump())
    session.flush()
    return cur_present


def delete_present(session: Session, owner: User, list_id: int, present_id: int) -> str:
    """Delete a present from one of the owner's lists. Returns its name.

    The database cascades to the purchase. session.delete() would load it.
    """
    present = lock_present(session, owner, list_id, present_id)
    name = present.name
    session.exec(delete(Present).where(Present.id == present.id))
    return name
