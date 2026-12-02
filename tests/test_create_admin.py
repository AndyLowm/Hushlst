from sqlmodel import select

from app.models import User
from app.scripts.create_admin import main as create_admin_cli
from app.services.auth import hash_password


def answer(monkeypatch, *, username="andy", email="andy@example.com", password="correct-horse", again=None):
    answers = iter([username, email, "Andrew", "Lowman", ""])
    passwords = iter([password, password if again is None else again])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    monkeypatch.setattr("app.scripts.create_admin.getpass", lambda prompt="": next(passwords))


def users(session):
    session.expire_all()
    return session.exec(select(User)).all()


def test_creates_an_admin_account(engine, session, monkeypatch, capsys):
    monkeypatch.setattr("app.dependencies.database.engine", engine)
    answer(monkeypatch, username="Andy")
    assert create_admin_cli([]) == 0
    [user] = users(session)
    assert user.username == "andy"
    assert user.last_name == "Lowman"
    assert user.is_admin is True
    assert "@andy" in capsys.readouterr().out


def test_mismatched_passwords_create_nothing(engine, session, monkeypatch, capsys):
    monkeypatch.setattr("app.dependencies.database.engine", engine)
    answer(monkeypatch, again="something-else")
    assert create_admin_cli([]) == 1
    assert users(session) == []
    assert "don't match" in capsys.readouterr().err


def test_invalid_details_create_nothing(engine, session, monkeypatch, capsys):
    monkeypatch.setattr("app.dependencies.database.engine", engine)
    answer(monkeypatch, email="not-an-email", password="short")
    assert create_admin_cli([]) == 1
    assert users(session) == []
    err = capsys.readouterr().err
    assert "email:" in err
    assert "password:" in err


def test_taken_username_creates_nothing(engine, session, monkeypatch, capsys):
    session.add(User(username="andy", email="other@example.com", password_hash=hash_password("x" * 8), first_name="A"))
    session.commit()
    monkeypatch.setattr("app.dependencies.database.engine", engine)
    answer(monkeypatch)
    assert create_admin_cli([]) == 1
    assert len(users(session)) == 1
    assert "username:" in capsys.readouterr().err


def test_promotes_an_existing_account(engine, session, monkeypatch):
    session.add(User(username="andy", email="andy@example.com", password_hash=hash_password("x" * 8), first_name="A"))
    session.commit()
    monkeypatch.setattr("app.dependencies.database.engine", engine)
    assert create_admin_cli(["--promote", "Andy@Example.com"]) == 0
    [user] = users(session)
    assert user.is_admin is True


def test_promoting_an_unknown_user_fails(engine, monkeypatch, capsys):
    monkeypatch.setattr("app.dependencies.database.engine", engine)
    assert create_admin_cli(["--promote", "nobody"]) == 1
    assert "No user found" in capsys.readouterr().err
