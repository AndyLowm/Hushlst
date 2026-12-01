"""Invitation links for joining a family. Many people can use one until it expires."""

import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from app.dependencies.config import settings
from app.models import Family, FamilyInvitation, FamilyMember, User
from app.services.families import is_member, lock_family
from app.utils import as_utc, hash_token

INVITATION_LIFETIME = timedelta(days=7)


class InvalidInvitation(Exception):
    """The link doesn't exist or has expired, or its family has been deleted."""


class AlreadyMember(Exception):
    """They're already in the family."""


def create_invitation(session: Session, owner: User, family_id: int) -> tuple[Family, str]:
    """Make an invitation to one of the owner's families.

    Returns the family and the raw token; only the token's hash is stored.
    """
    family = lock_family(session, owner, family_id)  # so it can't be deleted before the invitation is saved
    raw_token = secrets.token_urlsafe(32)
    session.add(
        FamilyInvitation(
            family_id=family.id,
            token_hash=hash_token(raw_token),
            expires_at=datetime.now(UTC) + INVITATION_LIFETIME,
        )
    )
    session.flush()
    return family, raw_token


def get_valid_invitation(session: Session, raw_token: str) -> FamilyInvitation:
    statement = (
        select(FamilyInvitation)
        .where(FamilyInvitation.token_hash == hash_token(raw_token))
        .execution_options(populate_existing=True)  # always the database's version, even if already loaded
    )
    invitation = session.exec(statement).first()
    if invitation is None or as_utc(invitation.expires_at) <= datetime.now(UTC):
        raise InvalidInvitation
    return invitation


def get_invited_family(session: Session, raw_token: str) -> tuple[Family, User]:
    """The family an invitation is for, and its owner."""
    invitation = get_valid_invitation(session, raw_token)
    row = session.exec(
        select(Family, User).join(User, User.id == Family.owner_id).where(Family.id == invitation.family_id)
    ).first()
    if row is None:
        raise InvalidInvitation  # deleted since the line above
    return row[0], row[1]


def accept_invitation(session: Session, user: User, raw_token: str) -> Family:
    """Add the user to the family they were invited to."""
    family_id = get_valid_invitation(session, raw_token).family_id

    # Lock the family, not the invitation: deleting a family locks it before its invitations, so
    # locking them in the other order could deadlock. Locked here rather than with lock_family(),
    # which is only for its owner.
    family = session.exec(select(Family).where(Family.id == family_id).with_for_update()).first()
    if family is None:
        raise InvalidInvitation
    get_valid_invitation(session, raw_token)  # may have stopped working while we waited
    if is_member(session, user, family):
        raise AlreadyMember

    session.add(FamilyMember(family_id=family.id, user_id=user.id))
    try:
        session.flush()
    except IntegrityError:
        # The lock prevents this on Postgres. The primary key is the backstop.
        raise AlreadyMember from None
    return family


def invitation_link(raw_token: str) -> str:
    return f"{settings.app_url.rstrip('/')}/invite/{raw_token}"
