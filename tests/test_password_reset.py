from datetime import UTC, datetime, timedelta

import pytest
from sqlmodel import select

from app.models import PasswordResetToken, User, UserSession
from app.scripts.reset_password import main as reset_password_cli
from app.scripts.reset_password import make_reset_message
from app.services.auth import authenticate, create_session, hash_password
from app.services.password_reset import (
    InvalidResetToken,
    create_reset_token,
    get_valid_reset_token,
    reset_link,
    reset_password,
)
from app.utils import hash_token


def make_user(session, username="sarah"):
    user = User(
        username=username,
        email=f"{username}@example.com",
        password_hash=hash_password("old-password"),
        first_name=username.title(),
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def make_token(session, user):
    """A saved reset token, so the test browser (its own session) can see it."""
    token = create_reset_token(session, user)
    session.commit()
    return token


def reset(client, token, password="new-password", confirm=None):
    return client.post(
        f"/reset/{token}",
        data={"password": password, "confirm_password": confirm or password},
        follow_redirects=False,
    )


def test_reset_changes_password(client, session):
    user = make_user(session)
    token = make_token(session, user)

    assert "Choose a new password" in client.get(f"/reset/{token}").text
    response = reset(client, token)
    assert response.status_code == 303
    assert response.headers["location"] == "/login?reset=1"

    session.expire_all()
    assert authenticate(session, "sarah", "new-password") is not None
    assert authenticate(session, "sarah", "old-password") is None


def test_token_only_works_once(client, session):
    token = make_token(session, make_user(session))
    assert reset(client, token).status_code == 303
    assert "This reset link doesn't work" in client.get(f"/reset/{token}").text
    assert reset(client, token, password="another-password").status_code == 400


def test_expired_token_rejected(client, session):
    token = make_token(session, make_user(session))
    row = session.exec(select(PasswordResetToken)).one()
    row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    session.add(row)
    session.commit()

    assert "This reset link doesn't work" in client.get(f"/reset/{token}").text
    assert reset(client, token).status_code == 400


def test_unknown_token_rejected(client):
    assert "This reset link doesn't work" in client.get("/reset/made-up").text


def test_mismatched_or_short_password(client, session):
    token = make_token(session, make_user(session))
    assert "The two passwords don&#39;t match." in reset(client, token, confirm="different-one").text
    assert "at least 8 characters" in reset(client, token, password="short").text


def test_reset_logs_out_everywhere_and_clears_other_links(client, session):
    user = make_user(session)
    create_session(session, user)
    create_session(session, user)
    session.commit()
    other_token = make_token(session, user)
    token = make_token(session, user)

    assert reset(client, token).status_code == 303
    session.expire_all()
    assert session.exec(select(UserSession)).all() == []
    remaining = session.exec(select(PasswordResetToken)).all()
    assert [t.token_hash for t in remaining] == [hash_token(token)]  # only the used one is kept
    assert "This reset link doesn't work" in client.get(f"/reset/{other_token}").text


def test_only_hash_is_stored(session):
    token = create_reset_token(session, make_user(session))
    row = session.exec(select(PasswordResetToken)).one()
    assert row.token_hash == hash_token(token)
    assert token not in row.token_hash


def test_owner_created_token_records_who_made_it(session):
    owner = make_user(session, "andy")
    sarah = make_user(session, "sarah")
    create_reset_token(session, sarah, created_by=owner)
    assert session.exec(select(PasswordResetToken)).one().created_by_id == owner.id


def test_cli_message(session):
    make_user(session)
    message = make_reset_message(session, "Sarah")
    assert message.startswith("Reset link for Sarah (@sarah), valid for 24 hours:")
    raw_token = message.rsplit("/reset/", 1)[1]
    assert message.endswith(reset_link(raw_token))
    assert make_reset_message(session, "nobody") is None


def test_creating_a_token_leaves_the_commit_to_the_caller(session):
    user = make_user(session)
    create_reset_token(session, user)
    session.rollback()
    assert session.exec(select(PasswordResetToken)).all() == []


def test_resetting_leaves_the_commit_to_the_caller(session):
    user = make_user(session)
    token = make_token(session, user)
    reset_password(session, token, "new-password")
    session.rollback()
    assert authenticate(session, "sarah", "old-password") is not None
    assert get_valid_reset_token(session, token) is not None


def test_cli_saves_the_token_it_prints(engine, session, monkeypatch, capsys):
    make_user(session)
    monkeypatch.setattr("app.dependencies.database.engine", engine)
    assert reset_password_cli(["sarah"]) == 0
    raw_token = capsys.readouterr().out.strip().rsplit("/reset/", 1)[1]
    assert get_valid_reset_token(session, raw_token) is not None


def test_posting_an_invalid_token_shows_the_invalid_link_page(client):
    response = reset(client, "made-up")
    assert response.status_code == 400
    assert "This reset link doesn't work" in response.text


def test_services_raise_for_an_invalid_token(session):
    with pytest.raises(InvalidResetToken):
        get_valid_reset_token(session, "made-up")
    with pytest.raises(InvalidResetToken):
        reset_password(session, "made-up", "new-password")
