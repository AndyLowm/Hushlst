"""What's been bought, for family members. The list's owner must never see any of this.

Callers check that the viewer isn't the owner: get_member() in app.services.families refuses it.
"""

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, delete, select

from app.models import Present, PresentList, Purchase, User


class AlreadyBought(Exception):
    """Someone has bought it, or it was deleted meanwhile. Look the present up again to tell which."""


class PurchaseNotFound(Exception):
    """They haven't bought that present, or have already undone it."""


def get_buyers(session: Session, present_list: PresentList) -> dict[int, User]:
    """Who bought what: present id to buyer. Presents nobody has bought aren't in it."""
    statement = (
        select(Purchase.present_id, User)
        .join(User, User.id == Purchase.bought_by_id)
        .join(Present, Present.id == Purchase.present_id)
        .where(Present.present_list_id == present_list.id)
    )
    return {present_id: buyer for present_id, buyer in session.exec(statement)}


def mark_bought(session: Session, buyer: User, present: Present) -> None:
    """No lock: the unique constraint on present_id decides who got there first."""
    session.add(Purchase(present_id=present.id, bought_by_id=buyer.id))
    try:
        session.flush()
    except IntegrityError:
        raise AlreadyBought from None


def undo_purchase(session: Session, buyer: User, present: Present) -> None:
    """One DELETE, matching the buyer, so there's nothing to lock and nobody can undo someone else's."""
    statement = delete(Purchase).where(Purchase.present_id == present.id, Purchase.bought_by_id == buyer.id)
    if session.exec(statement).rowcount == 0:
        raise PurchaseNotFound
