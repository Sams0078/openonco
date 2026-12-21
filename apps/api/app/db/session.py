"""Lazy engine/session factories. Importing this module never opens a connection."""

from collections.abc import Iterator
from functools import lru_cache

import structlog
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

log = structlog.get_logger("db")


@lru_cache
def get_engine() -> Engine:
    return create_engine(
        get_settings().database_url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": 3},
    )


@lru_cache
def get_sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with get_sessionmaker()() as session:
        yield session


def ping_db() -> bool:
    """True if `SELECT 1` succeeds. Logs only the exception class (never the URL)."""
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:
        log.warning("db_ping_failed", exc_type=type(exc).__name__)
        return False
    return True
