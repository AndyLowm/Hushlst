"""One-time password reset links, delivered by a person (family owner or admin CLI), not email."""

import secrets
from datetime import UTC, datetime, timedelta

from sqlmodel import Session, delete, select

from app.dependencies.config import settings
from app.models import PasswordResetToken, User, UserSession
from app.services.auth import hash_password, lock_user
from app.utils import as_utc, hash_token

RESET_LIFETIME = timedelta(hours=24)


class InvalidResetToken(Exception):
    """The link doesn't exist, has expired, or has already been used."""


def create_reset_token(session: Session, user: User, created_by: User | None = None) -> str:
    """Make a reset token for `user`. Returns the raw token; only its hash is stored.

    `created_by` is the family owner who asked for it, or None when it comes from the CLI.
    """
    raw_token = secrets.token_urlsafe(32)
    session.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            created_by_id=created_by.id if created_by else None,
            expires_at=datetime.now(UTC) + RESET_LIFETIME,
        )
    )
    return raw_token


def reset_link(raw_token: str) -> str:
    return f"{settings.app_url.rstrip('/')}/reset/{raw_token}"


def get_valid_reset_token(session: Session, raw_token: str) -> PasswordResetToken:
    statement = (
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == hash_token(raw_token))
        .execution_options(populate_existing=True)  # always the database's version, even if already loaded
    )
    token = session.exec(statement).first()
    if token is None or token.used_at is not None or as_utc(token.expires_at) <= datetime.now(UTC):
        raise InvalidResetToken
    return token


def reset_password(session: Session, raw_token: str, new_password: str) -> User:
    """Set a new password, use up the token, and log the user out everywhere."""
    user_id = get_valid_reset_token(session, raw_token).user_id
    password_hash = hash_password(new_password)  # slow, so done before taking the lock

    # Resets for one user queue up here. Locking the token instead could deadlock,
    # because a reset also deletes the user's other tokens.
    user = lock_user(session, user_id)
    if user is None:
        raise InvalidResetToken
    token = get_valid_reset_token(session, raw_token)  # may have been used while we waited

    user.password_hash = password_hash
    token.used_at = datetime.now(UTC)
    session.add_all([user, token])
    session.exec(delete(UserSession).where(UserSession.user_id == user.id))
    session.exec(
        delete(PasswordResetToken).where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.id != token.id,
            PasswordResetToken.used_at.is_(None),
        )
    )
    return user
