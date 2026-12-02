"""Make the app's admin account. Sign-up is invite-only, so the first account has to come from here.

Usage:
    uv run python -m app.scripts.create_admin                                   (asks for the details)
    uv run python -m app.scripts.create_admin --promote <username or email>     (an existing account)

Uses whichever database ENVIRONMENT points at (SQLite locally, Supabase in production).
"""

import argparse
import sys
from getpass import getpass

from pydantic import ValidationError
from sqlmodel import Session

from app.models import User
from app.routers.helpers import form_errors
from app.schema.user import UserCreate
from app.services.auth import RegistrationError, find_user_by_login, register_user


def create_admin(session: Session, data: UserCreate) -> User:
    """Raises RegistrationError if the username or email is taken."""
    user = register_user(session, data)
    user.is_admin = True
    session.flush()
    return user


def promote_admin(session: Session, login: str) -> User | None:
    """Make an existing account the admin. None if there's no such user."""
    user = find_user_by_login(session, login)
    if user is None:
        return None
    user.is_admin = True
    session.flush()
    return user


def ask_for_details() -> dict[str, str] | None:
    """None if the two passwords don't match."""
    details = {
        "username": input("Username: "),
        "email": input("Email: "),
        "first_name": input("First name: "),
        "last_name": input("Last name (optional): ").strip(),
        "nickname": input("Nickname (optional): ").strip(),
    }
    password = getpass("Password (at least 8 characters): ")
    if getpass("Password again: ") != password:
        return None
    details["password"] = password
    return details


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create the admin account, or make an existing account the admin.")
    parser.add_argument("--promote", metavar="LOGIN", help="username or email of an existing account")
    args = parser.parse_args(argv)

    from app.dependencies.database import engine  # imported here so tests can point it at their database

    if args.promote:
        with Session(engine) as session:
            user = promote_admin(session, args.promote)
            if user is None:
                print(f"No user found for {args.promote!r}.", file=sys.stderr)
                return 1
            session.commit()
            print(f"{user.display_name} (@{user.username}) is now the admin.")
        return 0

    details = ask_for_details()
    if details is None:
        print("The two passwords don't match.", file=sys.stderr)
        return 1
    try:
        data = UserCreate(
            username=details["username"],
            email=details["email"],
            password=details["password"],
            first_name=details["first_name"],
            last_name=details["last_name"] or None,
            nickname=details["nickname"] or None,
        )
    except ValidationError as exc:
        for field, message in form_errors(exc).items():
            print(f"{field}: {message}", file=sys.stderr)
        return 1

    with Session(engine) as session:
        try:
            user = create_admin(session, data)
        except RegistrationError as exc:
            print(f"{exc.field}: {exc.message}", file=sys.stderr)
            return 1
        session.commit()
        print(f"Created the admin account @{user.username}. Log in at /login.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
