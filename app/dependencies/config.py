from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[1]  # app/
PROJECT_ROOT = BASE_DIR.parent  # repo root (.env, hushlst.db)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "hushlst"
    debug: bool = False
    environment: Literal["development", "production"] = "development"
    app_url: str = "http://localhost:8000"  # used to build full links, e.g. password resets
    database_url: str | None = None  # Supabase connection string, required in production

    @model_validator(mode="after")
    def _require_db_url_in_production(self) -> Self:
        if self.environment == "production" and not self.database_url:
            raise ValueError("DATABASE_URL must be set when ENVIRONMENT=production")
        return self

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def sqlalchemy_url(self) -> str:
        if not self.is_production:
            return f"sqlite:///{PROJECT_ROOT / 'hushlst.db'}"
        url = self.database_url
        # Supabase gives postgres:// or postgresql://; point SQLAlchemy at psycopg 3
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url.removeprefix(prefix)
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
