from collections.abc import Generator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import Engine, event
from sqlmodel import Session, SQLModel, create_engine

import app.models  # noqa: F401  register every table on SQLModel.metadata
from app.dependencies.config import settings


def enable_sqlite_foreign_keys(engine: Engine) -> None:
    """SQLite ignores foreign keys unless this pragma runs on every new connection."""

    @event.listens_for(engine, "connect")
    def _set_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


if settings.is_production:
    engine = create_engine(
        settings.sqlalchemy_url,
        echo=settings.debug,
        pool_pre_ping=True,  # drop dead pooled connections (Supabase closes idle ones)
        connect_args={
            "sslmode": "require",
            "prepare_threshold": None,  # compatible with Supabase's transaction pooler (port 6543)
        },
    )
else:
    engine = create_engine(
        settings.sqlalchemy_url,
        echo=settings.debug,
        connect_args={"check_same_thread": False},  # SQLite with FastAPI's threadpool
    )
    enable_sqlite_foreign_keys(engine)


def create_db_and_tables() -> None:
    SQLModel.metadata.create_all(engine)


def get_session() -> Generator[Session]:
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]
