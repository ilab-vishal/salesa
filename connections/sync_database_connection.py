"""Synchronous database connection for Celery workers."""

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.exc import SQLAlchemyError
from typing import Generator

from config import parse

CONFIG = parse()

# Database config
POSTGRES_HOST = CONFIG["POSTGRES_HOST"]
POSTGRES_PORT = int(CONFIG["POSTGRES_PORT"])
POSTGRES_USER = CONFIG["POSTGRES_USER"]
POSTGRES_PASSWORD = CONFIG["POSTGRES_PASSWORD"]
POSTGRES_DB = CONFIG["POSTGRES_DB"]

_sync_engine = None
_SessionLocal = None


def init_sync_database() -> None:
    """Initialize the synchronous database engine and session factory."""
    global _sync_engine, _SessionLocal

    if _sync_engine is not None:
        return

    db_url = (
        f"postgresql+psycopg2://{POSTGRES_USER}:{POSTGRES_PASSWORD}"
        f"@{POSTGRES_HOST}:{POSTGRES_PORT}/{POSTGRES_DB}"
    )

    _sync_engine = create_engine(
        db_url,
        echo=False,
        pool_size=5,
        max_overflow=10,
        pool_pre_ping=True,
        pool_recycle=3600,
    )
    _SessionLocal = sessionmaker(bind=_sync_engine, autoflush=False, autocommit=False)


def get_sync_db_session() -> Generator[Session, None, None]:
    """Get a synchronous database session."""
    if _SessionLocal is None:
        init_sync_database()

    session = _SessionLocal()
    try:
        yield session
    except SQLAlchemyError as e:
        session.rollback()
        raise
    finally:
        session.close()


def close_sync_database() -> None:
    """Close the synchronous database engine."""
    global _sync_engine, _SessionLocal

    if _sync_engine is not None:
        _sync_engine.dispose()
        _sync_engine = None
        _SessionLocal = None

def create_sync_tables() -> None:
    """Create all synchronous database tables."""
    from models import Base
    Base.metadata.create_all(bind=_sync_engine)

def create_database_if_not_exists() -> None:
    """Create the database if it doesn't exist."""
    default_engine = create_engine(
        f"postgresql+psycopg2://{POSTGRES_USER}:{POSTGRES_PASSWORD}@{POSTGRES_HOST}:{POSTGRES_PORT}/postgres",
        echo=False,
        isolation_level="AUTOCOMMIT",
    )
    db_exists = False
    with default_engine.connect() as conn:
        result = conn.execute(text("SELECT 1 FROM pg_database WHERE datname = :dbname"), {"dbname": POSTGRES_DB})
        db_exists = result.fetchone() is not None
    
    if not db_exists:
        with default_engine.connect() as conn:
            conn.execute(text(f"CREATE DATABASE {POSTGRES_DB}"))
    default_engine.dispose()

