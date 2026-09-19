"""Runtime configuration, read from environment variables (or a local .env file).

Everything deployment-specific lives here so that moving to a host later means
setting env vars, not editing code.
"""

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://localhost:5432/book_club"
    # Kept as a plain comma-separated string: pydantic-settings would otherwise
    # insist on JSON syntax for a list, which is awkward to type into a host's UI.
    cors_origins: str = "http://localhost:5173"
    open_library_user_agent: str = "BookClubDashboard/0.1 (contact: unset)"
    # Only the test suite reads this. It lives here so it can come from .env like
    # everything else, instead of needing a separate shell export.
    test_database_url: str = "postgresql+psycopg://localhost:5432/book_club_test"

    @field_validator("database_url", "test_database_url")
    @classmethod
    def use_psycopg_driver(cls, url: str) -> str:
        # Hosts (Render, Heroku, ...) typically hand out "postgres://..." or
        # "postgresql://...". SQLAlchemy would read those as the older psycopg2
        # driver, which we don't install, so rewrite to the psycopg v3 dialect.
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix) :]
        return url

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
