"""Database engine and session management supporting SQLite and MySQL 8.0."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

import certifi
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, scoped_session, sessionmaker

from config import Config
from database.models import Base


def build_engine(database_url: str | None = None) -> Engine:
    """Create a SQLAlchemy engine configured for SQLite or MySQL."""
    url = database_url or Config.DATABASE_URL
    if url.startswith("mysql://"):
        url = f"mysql+pymysql://{url[len('mysql://'):]}"
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    if url.startswith("mysql+pymysql://"):
        connect_args.update(
            {
                "ssl_ca": certifi.where(),
                "ssl_verify_cert": True,
                "ssl_verify_identity": True,
                "ssl_disabled": False,
            }
        )
    engine = create_engine(url, connect_args=connect_args, pool_pre_ping=True, future=True)

    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


engine = build_engine()
SessionFactory = scoped_session(sessionmaker(bind=engine, autoflush=False, expire_on_commit=False))


def _apply_sqlite_migrations(eng: Engine) -> None:
    """Idempotently add newly introduced columns when upgrading an existing SQLite DB."""
    if eng.dialect.name != "sqlite":
        return
    with eng.begin() as conn:
        dest_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(destinations)"))}
        if dest_cols and "region" not in dest_cols:
            conn.execute(text("ALTER TABLE destinations ADD COLUMN region VARCHAR(40) NOT NULL DEFAULT 'South'"))

        amenity_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(local_amenities)"))}
        if amenity_cols and "diet_type" not in amenity_cols:
            conn.execute(text("ALTER TABLE local_amenities ADD COLUMN diet_type VARCHAR(32) NOT NULL DEFAULT 'Stay'"))

        spot_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(nearby_spots)"))}
        if spot_cols and "image_url" not in spot_cols:
            conn.execute(text("ALTER TABLE nearby_spots ADD COLUMN image_url VARCHAR(500) NOT NULL DEFAULT ''"))


def _is_duplicate_table_error(error: OperationalError) -> bool:
    return bool(error.orig.args) and error.orig.args[0] == 1050


def init_db(target_engine: Engine | None = None) -> None:
    """Create all tables defined in ORM metadata and apply lightweight column migrations."""
    eng = target_engine or engine
    max_attempts = len(Base.metadata.tables) + 1
    for attempt in range(max_attempts):
        try:
            Base.metadata.create_all(bind=eng, checkfirst=True)
            break
        except OperationalError as error:
            if (
                eng.dialect.name not in {"mysql", "mariadb"}
                or not _is_duplicate_table_error(error)
                or attempt == max_attempts - 1
            ):
                raise
    _apply_sqlite_migrations(eng)


@contextmanager
def get_db_session(target_factory: scoped_session | sessionmaker | None = None) -> Iterator[Session]:
    """Provide a transactional database session scope."""
    factory = target_factory or SessionFactory
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()