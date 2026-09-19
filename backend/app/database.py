"""SQLAlchemy engine/session setup and the declarative Base."""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

# pool_pre_ping makes the pool test a connection before using it, so a
# database restart (common on managed hosts) doesn't surface as a 500.
engine = create_engine(get_settings().database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request, always closed afterwards.

    Routers call db.commit() themselves when they mutate data, which keeps the
    transaction boundary visible in the route code.
    """
    with SessionLocal() as db:
        yield db
