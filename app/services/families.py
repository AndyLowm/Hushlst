"""Families, as seen by one of their members. The owner has a FamilyMember row too."""

from typing import NamedTuple

from sqlmodel import Session, func, select

from app.models import Family, FamilyMember, User


class FamilyNotFound(Exception):
    """No such family, or they aren't in it. Callers can't tell which."""


class MemberNotFound(Exception):
    """No such person in that family, or it's the viewer."""


class FamilyWithCount(NamedTuple):
    family: Family
    member_count: int


def get_families_with_counts(session: Session, user: User) -> list[FamilyWithCount]:
    """The families the user is in, by name, with how many members each one has."""
    joined = select(FamilyMember.family_id).where(FamilyMember.user_id == user.id)
    statement = (
        select(Family, func.count(FamilyMember.user_id))
        .join(FamilyMember, FamilyMember.family_id == Family.id)
        .where(Family.id.in_(joined))
        .group_by(Family.id)
        .order_by(func.lower(Family.name), Family.id)
    )
    return [FamilyWithCount(family, count) for family, count in session.exec(statement)]


def get_family(session: Session, user: User, family_id: int) -> Family:
    family = session.exec(
        select(Family)
        .join(FamilyMember, FamilyMember.family_id == Family.id)
        .where(Family.id == family_id, FamilyMember.user_id == user.id)
    ).first()
    if family is None:
        raise FamilyNotFound
    return family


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
