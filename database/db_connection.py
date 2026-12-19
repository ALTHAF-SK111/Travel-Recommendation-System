"""Database engine and session management supporting SQLite and MySQL 8.0."""

from __future__ import annotations

from contextlib import contextmanager
import os
from typing import Iterator

import certifi
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import OperationalError, SQLAlchemyError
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


def diagnose_database_connection() -> dict[str, bool | str]:
    """Check DATABASE_URL shape and reachability without returning secret values."""
    env_present = bool(os.environ.get("DATABASE_URL", "").strip())
    result: dict[str, bool | str] = {
        "database_url_present": env_present,
        "connection_ok": False,
        "status": "configuration_missing",
    }
    if not env_present:
        return result

    try:
        parsed_url = make_url(Config.DATABASE_URL)
    except (TypeError, ValueError):
        result["status"] = "invalid_database_url"
        return result

    is_mysql = parsed_url.drivername in {"mysql", "mysql+pymysql"}
    result.update(
        {
            "mysql_driver": is_mysql,
            "username_present": bool(parsed_url.username),
            "password_present": bool(parsed_url.password),
            "hostname_present": bool(parsed_url.host),
            "port_present": parsed_url.port is not None,
            "database_present": bool(parsed_url.database),
        }
    )
    if not is_mysql:
        result["status"] = "unsupported_database_scheme"
        return result
    if not all(
        (
            parsed_url.username,
            parsed_url.password,
            parsed_url.host,
            parsed_url.port,
            parsed_url.database,
        )
    ):
        result["status"] = "incomplete_database_url"
        return result

    diagnostic_engine = None
    try:
        diagnostic_engine = build_engine(Config.DATABASE_URL)
        with diagnostic_engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        result.update({"connection_ok": True, "status": "connected"})
    except SQLAlchemyError as error:
        error_code = error.orig.args[0] if getattr(error, "orig", None) and error.orig.args else None
        result["status"] = "authentication_failed" if error_code == 1045 else "connection_failed"
    finally:
        if diagnostic_engine is not None:
            diagnostic_engine.dispose()
    return result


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


if __name__ == "__main__":
    import json

    print(json.dumps(diagnose_database_connection(), indent=2))