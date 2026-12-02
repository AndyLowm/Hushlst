import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.dependencies.database import enable_sqlite_foreign_keys, get_session
from app.dependencies.invitations import require_signup_invitation
from app.main import app


@pytest.fixture
def engine():
    """A fresh in-memory SQLite database per test, built straight from the models."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    enable_sqlite_foreign_keys(engine)
    SQLModel.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def session(engine):
    with Session(engine) as session:
        yield session


def make_client(engine, *, invite_only: bool):
    def get_test_session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = get_test_session
    if not invite_only:
        app.dependency_overrides[require_signup_invitation] = lambda: None
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture
def client(engine):
    """A test browser for the app, wired to the test database. Anyone can sign up, invited or not."""
    yield from make_client(engine, invite_only=False)


@pytest.fixture
def invite_only_client(engine):
    """Like client, but sign-up needs an invitation, as in the real app."""
    yield from make_client(engine, invite_only=True)
