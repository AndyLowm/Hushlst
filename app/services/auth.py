"""Sign-up, login and sessions. Routes call these; they hold the rules."""

import secrets
from datetime import UTC, datetime, timedelta

from pwdlib import PasswordHash
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, delete, select

from app.models import User, UserSession
from app.schema.user import UserCreate
from app.utils import as_utc, hash_token, normalise_email, normalise_identifier

SESSION_LIFETIME = timedelta(days=30)

_password_hash = PasswordHash.recommended()  # Argon2id
# Checked against when a login names an unknown user, so both cases take the same time
# and response timing doesn't reveal which usernames exist.
_DUMMY_HASH = _password_hash.hash("not-a-real-password")


class RegistrationError(Exception):
    """Sign-up failed. `field` says which form field the message belongs to."""

    def __init__(self, field: str, message: str):
        super().__init__(message)
        self.field = field
        self.message = message


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return _password_hash.verify(password, password_hash)


def find_user_by_login(session: Session, login: str) -> User | None:
    """Look a user up by username or email (anything containing '@' is treated as an email)."""
    login = login.strip()
    if "@" in login:
        statement = select(User).where(User.email == normalise_email(login))
    else:
        statement = select(User).where(User.username == normalise_identifier(login))
    return session.exec(statement).first()


def register_user(session: Session, data: UserCreate) -> User:
    if session.exec(select(User).where(User.username == data.username)).first():
        raise RegistrationError("username", "That username is already taken.")
    if session.exec(select(User).where(User.email == data.email)).first():
        raise RegistrationError("email", "An account with that email already exists.")

    user = User(
        username=data.username,
        email=data.email,
        password_hash=hash_password(data.password),
        first_name=data.first_name,
        last_name=data.last_name,
        nickname=data.nickname,
    )
    session.add(user)
    try:
        session.flush()  # also gives the user an id
    except IntegrityError:
        # Two sign-ups raced past the checks above; the unique indexes caught it.
        raise RegistrationError("username", "That username or email is already taken.") from None
    return user


def lock_user(session: Session, user_id: int) -> User | None:
    """Lock a user's row until the route commits or rolls back (Postgres only; SQLite ignores it)."""
    statement = (
        select(User)
        .where(User.id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)  # read what's in the database now, not what we loaded earlier
    )
    return session.exec(statement).first()


def authenticate(session: Session, login: str, password: str) -> User | None:
    user = find_user_by_login(session, login)
    if user is None:
        verify_password(password, _DUMMY_HASH)
        return None
    checked_hash = user.password_hash
    if not verify_password(password, checked_hash):
        return None

    # A password reset may have finished during the slow check above. The lock also makes
    # any reset wait for this login's session, so "log out everywhere" doesn't miss it.
    user = lock_user(session, user.id)
    if user is None or user.password_hash != checked_hash:
        return None
    return user


def create_session(session: Session, user: User) -> str:
    """Log a user in. Returns the raw token for the cookie; only its hash is stored."""
    raw_token = secrets.token_urlsafe(32)
    session.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            expires_at=datetime.now(UTC) + SESSION_LIFETIME,
        )
    )
    return raw_token


def get_user_for_session_token(session: Session, raw_token: str) -> User | None:
    user_session = session.exec(
        select(UserSession).where(UserSession.token_hash == hash_token(raw_token))
    ).first()
    if user_session is None or as_utc(user_session.expires_at) <= datetime.now(UTC):
        return None
    return session.get(User, user_session.user_id)


def delete_session(session: Session, raw_token: str) -> None:
    session.exec(delete(UserSession).where(UserSession.token_hash == hash_token(raw_token)))
