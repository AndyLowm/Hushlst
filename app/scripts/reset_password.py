"""Admin fallback: print a password reset link for a user.

Usage: uv run python -m app.scripts.reset_password <username or email>

Uses whichever database ENVIRONMENT points at (SQLite locally, Supabase in production).
"""

import argparse
import sys

from sqlmodel import Session

from app.services.auth import find_user_by_login
from app.services.password_reset import RESET_LIFETIME, create_reset_token, reset_link


def make_reset_message(session: Session, login: str) -> str | None:
    user = find_user_by_login(session, login)
    if user is None:
        return None
    link = reset_link(create_reset_token(session, user))
    hours = int(RESET_LIFETIME.total_seconds() // 3600)
    return f"Reset link for {user.display_name} (@{user.username}), valid for {hours} hours:\n{link}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Print a one-time password reset link for a user.")
    parser.add_argument("login", help="username or email")
    args = parser.parse_args(argv)

    from app.dependencies.database import engine  # imported here so tests can use make_reset_message alone

    with Session(engine) as session:
        message = make_reset_message(session, args.login)
        session.commit()  # before printing, so the link works as soon as it's seen
    if message is None:
        print(f"No user found for {args.login!r}.", file=sys.stderr)
        return 1
    print(message)
    return 0


if __name__ == "__main__":
    sys.exit(main())
