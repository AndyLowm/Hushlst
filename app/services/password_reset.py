"""One-time password reset links, delivered by a person (family owner or admin CLI), not email."""

import secrets
from datetime import UTC, datetime, timedelta

from sqlmodel import Session, delete, select

from app.dependencies.config import settings
from app.models import PasswordResetToken, User, UserSession
from app.services.auth import hash_password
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
    session.commit()
    return raw_token


def reset_link(raw_token: str) -> str:
    return f"{settings.app_url.rstrip('/')}/reset/{raw_token}"


def get_valid_reset_token(session: Session, raw_token: str) -> PasswordResetToken | None:
    token = session.exec(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(raw_token))
    ).first()
    if token is None or token.used_at is not None:
        return None
    if as_utc(token.expires_at) <= datetime.now(UTC):
        return None
    return token


def reset_password(session: Session, raw_token: str, new_password: str) -> User:
    """Set a new password, use up the token, and log the user out everywhere. One transaction."""
    token = get_valid_reset_token(session, raw_token)
    if token is None:
        raise InvalidResetToken
    user = session.get(User, token.user_id)

    user.password_hash = hash_password(new_password)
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
    session.commit()
    session.refresh(user)
    return user
