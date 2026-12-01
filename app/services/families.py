"""Families, as seen by one of their members. The owner has a FamilyMember row too."""

from typing import NamedTuple

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, delete, func, select

from app.models import Family, FamilyMember, User
from app.schema.family import FamilyCreate


class FamilyNameTaken(Exception):
    """The owner already has a family with this name (ignoring case)."""


class FamilyNotFound(Exception):
    """No such family, or the user isn't allowed to do that with it. Callers can't tell which."""


class MemberNotFound(Exception):
    """No such person in that family, or it's the viewer."""


class FamilyWithCount(NamedTuple):
    family: Family
    owner: User
    member_count: int


def get_families_with_counts(session: Session, user: User) -> list[FamilyWithCount]:
    """The families the user is in, by name, with who owns each one and how many members it has."""
    joined = select(FamilyMember.family_id).where(FamilyMember.user_id == user.id)
    statement = (
        select(Family, User, func.count(FamilyMember.user_id))
        .join(User, User.id == Family.owner_id)
        .join(FamilyMember, FamilyMember.family_id == Family.id)
        .where(Family.id.in_(joined))
        .group_by(Family.id, User.id)
        .order_by(func.lower(Family.name), Family.id)
    )
    return [FamilyWithCount(family, owner, count) for family, owner, count in session.exec(statement)]


def get_family(session: Session, user: User, family_id: int) -> Family:
    family = session.exec(
        select(Family)
        .join(FamilyMember, FamilyMember.family_id == Family.id)
        .where(Family.id == family_id, FamilyMember.user_id == user.id)
    ).first()
    if family is None:
        raise FamilyNotFound
    return family


def lock_family(session: Session, owner: User, family_id: int) -> Family:
    """Lock one of the owner's families until the route commits or rolls back (Postgres only; SQLite ignores it)."""
    statement = (
        select(Family)
        .where(Family.id == family_id, Family.owner_id == owner.id)
        .with_for_update()
        .execution_options(populate_existing=True)  # read what's in the database now, not what we loaded earlier
    )
    family = session.exec(statement).first()
    if family is None:
        raise FamilyNotFound
    return family


def is_member(session: Session, user: User, family: Family) -> bool:
    return session.get(FamilyMember, (family.id, user.id)) is not None


def create_family(session: Session, owner: User, data: FamilyCreate) -> Family:
    """Create a family, with its owner as the first member."""
    taken = session.exec(
        select(Family.id).where(
            Family.owner_id == owner.id,
            func.lower(Family.name) == func.lower(data.name),
        )
    ).first()
    if taken is not None:
        raise FamilyNameTaken

    family = Family(owner_id=owner.id, name=data.name)
    session.add(family)
    try:
        session.flush()
    except IntegrityError:
        # Two requests raced past the check above; the unique index caught it.
        raise FamilyNameTaken from None
    session.add(FamilyMember(family_id=family.id, user_id=owner.id))
    session.flush()
    return family


def delete_family(session: Session, owner: User, family_id: int) -> str:
    """Delete one of the owner's families. Returns its name. The database cascades to its members.

    One DELETE, so there's nothing to lock: of two requests at once, only one finds the row.
    """
    statement = (
        delete(Family)
        .where(Family.id == family_id, Family.owner_id == owner.id)
        .returning(Family.name)
    )
    name = session.exec(statement).scalar_one_or_none()
    if name is None:
        raise FamilyNotFound
    return name


def get_members(session: Session, family: Family) -> list[User]:
    """Everyone in the family: the owner, then the rest by first name."""
    statement = (
        select(User)
        .join(FamilyMember, FamilyMember.user_id == User.id)
        .where(FamilyMember.family_id == family.id)
        .order_by((User.id == family.owner_id).desc(), func.lower(User.first_name), User.id)
    )
    return list(session.exec(statement))


def get_member(session: Session, viewer: User, family: Family, member_id: int) -> User:
    """Someone else in the family. Never the viewer: they mustn't see what's been bought for them."""
    member = session.exec(
        select(User)
        .join(FamilyMember, FamilyMember.user_id == User.id)
        .where(FamilyMember.family_id == family.id, User.id == member_id, User.id != viewer.id)
    ).first()
    if member is None:
        raise MemberNotFound
    return member
