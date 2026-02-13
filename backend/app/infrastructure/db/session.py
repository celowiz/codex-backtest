"""Database engine and session factory configuration."""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def build_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy engine configured for SQLite and future PostgreSQL migration."""
    engine_kwargs: dict[str, object] = {"pool_pre_ping": True}

    is_sqlite = database_url.startswith("sqlite")
    if database_url.startswith("sqlite"):
        engine_kwargs["connect_args"] = {"check_same_thread": False}

    db_engine = create_engine(database_url, **engine_kwargs)

    if is_sqlite:
        # SQLite does not enforce foreign keys unless explicitly enabled per connection.
        @event.listens_for(db_engine, "connect")
        def _enable_sqlite_foreign_keys(dbapi_connection: object, _: object) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return db_engine


settings = get_settings()
engine: Engine = build_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, class_=Session)


def get_db() -> Generator[Session, None, None]:
    """Yield a database session for FastAPI dependency injection."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create tables for all registered ORM models."""
    from app.infrastructure.db.base import Base
    import app.infrastructure.db.models  # noqa: F401

    Base.metadata.create_all(bind=engine)
