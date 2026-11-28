from datetime import UTC, datetime, timedelta

import pytest
from sqlmodel import select

from app.dependencies.auth import SESSION_COOKIE
from app.models import User, UserSession

SIGNUP = {
    "username": "Andy",
    "email": "Andy@Example.com",
    "password": "correct-horse",
    "first_name": "Andrew",
    "last_name": "Lowman",
    "nickname": "",
}


def signup(client, **overrides):
    return client.post("/signup", data={**SIGNUP, **overrides})


def login(client, login="andy", password="correct-horse"):
    return client.post("/login", data={"login": login, "password": password})


def test_signup_creates_user_and_logs_in(client, session):
    response = signup(client)
    assert response.status_code == 200
    assert "Welcome, Andrew Lowman" in response.text
    assert SESSION_COOKIE in client.cookies

    user = session.exec(select(User)).one()
    assert user.username == "andy"
    assert user.email == "andy@example.com"
    assert user.nickname is None


def test_password_is_hashed_not_stored(client, session):
    signup(client)
    user = session.exec(select(User)).one()
    assert user.password_hash != "correct-horse"
    assert user.password_hash.startswith("$argon2id$")


def test_username_taken_ignoring_case(client):
    signup(client)
    client.cookies.clear()
    response = signup(client, username="ANDY", email="other@example.com")
    assert response.status_code == 400
    assert "That username is already taken." in response.text


def test_email_taken(client):
    signup(client)
    client.cookies.clear()
    response = signup(client, username="other", email="andy@EXAMPLE.com")
    assert response.status_code == 400
    assert "An account with that email already exists." in response.text


def test_signup_validation_errors_shown(client):
    response = signup(client, username="a b", password="short")
    assert response.status_code == 400
    assert "Usernames can only use letters" in response.text
    assert "at least 8 characters" in response.text
    assert 'value="a b"' in response.text  # form keeps what they typed


def test_login_with_username_or_email_any_case(client):
    signup(client)
    for name in ["andy", "ANDY", " Andy ", "andy@example.com", "ANDY@Example.COM"]:
        client.cookies.clear()
        response = login(client, login=name)
        assert "Welcome, Andrew Lowman" in response.text, name


def test_wrong_password_and_unknown_user_get_same_error(client):
    signup(client)
    client.cookies.clear()
    wrong_password = login(client, password="wrong-password")
    unknown_user = login(client, login="nobody")
    for response in (wrong_password, unknown_user):
        assert response.status_code == 400
        assert "Incorrect username or password." in response.text


def test_logout_ends_the_session(client, session):
    signup(client)
    old_cookie = client.cookies[SESSION_COOKIE]
    client.post("/logout")
    assert session.exec(select(UserSession)).all() == []

    client.cookies.set(SESSION_COOKIE, old_cookie)  # replaying the old cookie doesn't work
    assert "Sign up" in client.get("/").text


def test_logged_in_user_skips_login_page(client):
    signup(client)
    response = client.get("/login", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/"


def test_protected_page_redirects_to_login(client):
    from app.dependencies.auth import CurrentUserDep
    from app.main import app

    @app.get("/_test_protected")
    def protected(user: CurrentUserDep):
        return {"user": user.username}

    try:
        response = client.get("/_test_protected", follow_redirects=False)
        assert response.status_code == 303
        assert response.headers["location"] == "/login"

        signup(client)
        assert client.get("/_test_protected").json() == {"user": "andy"}
    finally:
        app.router.routes = [r for r in app.router.routes if getattr(r, "path", "") != "/_test_protected"]


def test_signup_is_all_or_nothing(client, session, monkeypatch):
    def fail(*args):
        raise RuntimeError("could not create session")

    monkeypatch.setattr("app.routers.auth.create_session", fail)
    with pytest.raises(RuntimeError):
        signup(client)
    assert session.exec(select(User)).all() == []

    monkeypatch.undo()
    assert signup(client).status_code == 200  # the username is still free


def test_expired_session_is_refused(client, session):
    signup(client)
    user_session = session.exec(select(UserSession)).one()
    user_session.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    session.add(user_session)
    session.commit()
    assert "Sign up" in client.get("/").text
