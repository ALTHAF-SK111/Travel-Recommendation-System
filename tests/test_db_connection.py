from unittest.mock import Mock

import certifi
import pytest
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

import database.db_connection as db_connection
from database.db_connection import build_engine
from database.models import Base, User


def test_generic_mysql_url_uses_pymysql_driver():
    engine = build_engine("mysql://user:password@example.com:4000/travel")
    try:
        assert engine.dialect.driver == "pymysql"
    finally:
        engine.dispose()


def test_mysql_engine_enforces_tls_with_verified_certifi_ca(monkeypatch):
    create_engine = Mock(return_value=Mock())
    monkeypatch.setattr(db_connection, "create_engine", create_engine)

    db_connection.build_engine("mysql://user:password@example.com:4000/travel")

    connect_args = create_engine.call_args.kwargs["connect_args"]
    assert connect_args["ssl_ca"] == certifi.where()
    assert connect_args["ssl_verify_cert"] is True
    assert connect_args["ssl_verify_identity"] is True
    assert connect_args["ssl_disabled"] is False


def test_encoded_tidb_credentials_parse_as_expected():
    parsed = make_url(
        "mysql+pymysql://travel%40app:p%40ss%3Aword%2F%23%25@tidb.example.com:4000/destinx"
    )

    assert parsed.username == "travel@app"
    assert parsed.password == "p@ss:word/#%"
    assert parsed.host == "tidb.example.com"
    assert parsed.port == 4000
    assert parsed.database == "destinx"


def test_database_diagnostic_reports_connection_without_exposing_credentials(monkeypatch):
    monkeypatch.setenv(
        "DATABASE_URL",
        "mysql+pymysql://travel%40app:p%40ss%3Aword@tidb.example.com:4000/destinx",
    )
    monkeypatch.setattr(
        db_connection.Config,
        "DATABASE_URL",
        "mysql+pymysql://travel%40app:p%40ss%3Aword@tidb.example.com:4000/destinx",
    )
    connection = Mock()
    connection.__enter__ = Mock(return_value=connection)
    connection.__exit__ = Mock(return_value=False)
    connection.execute.return_value = None
    diagnostic_engine = Mock()
    diagnostic_engine.connect.return_value = connection
    monkeypatch.setattr(db_connection, "build_engine", Mock(return_value=diagnostic_engine))

    result = db_connection.diagnose_database_connection()

    assert result["database_url_present"] is True
    assert result["connection_ok"] is True
    assert result["status"] == "connected"
    assert result["username_present"] is True
    assert result["password_present"] is True
    assert "travel" not in repr(result)
    assert "p%40ss" not in repr(result)
    diagnostic_engine.dispose.assert_called_once_with()


def test_database_diagnostic_handles_access_denied_without_leaking_details(monkeypatch):
    monkeypatch.setenv(
        "DATABASE_URL",
        "mysql+pymysql://secret-user:secret-password@tidb.example.com:4000/destinx",
    )
    monkeypatch.setattr(
        db_connection.Config,
        "DATABASE_URL",
        "mysql+pymysql://secret-user:secret-password@tidb.example.com:4000/destinx",
    )
    denied = OperationalError(
        "SELECT 1",
        {},
        Exception(1045, "Access denied for user secret-user using password secret-password"),
    )
    connection = Mock()
    connection.__enter__ = Mock(return_value=connection)
    connection.__exit__ = Mock(return_value=False)
    connection.execute.side_effect = denied
    diagnostic_engine = Mock()
    diagnostic_engine.connect.return_value = connection
    monkeypatch.setattr(db_connection, "build_engine", Mock(return_value=diagnostic_engine))

    result = db_connection.diagnose_database_connection()

    assert result["status"] == "authentication_failed"
    assert result["connection_ok"] is False
    assert "secret" not in repr(result)
    diagnostic_engine.dispose.assert_called_once_with()


def test_database_diagnostic_reports_missing_environment_variable(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)

    result = db_connection.diagnose_database_connection()

    assert result == {
        "database_url_present": False,
        "connection_ok": False,
        "status": "configuration_missing",
    }


def test_init_db_retries_mysql_duplicate_table_race(monkeypatch):
    engine = build_engine("mysql://user:password@example.com:4000/travel")
    create_all = Mock(
        side_effect=[
            OperationalError("CREATE TABLE", {}, Exception(1050, "table already exists")),
            None,
        ]
    )
    monkeypatch.setattr(Base.metadata, "create_all", create_all)

    try:
        db_connection.init_db(engine)
    finally:
        engine.dispose()

    assert create_all.call_count == 2
    assert create_all.call_args.kwargs["checkfirst"] is True


def test_init_db_does_not_retry_other_mysql_errors(monkeypatch):
    engine = build_engine("mysql://user:password@example.com:4000/travel")
    access_denied = OperationalError("CREATE TABLE", {}, Exception(1045, "access denied"))
    create_all = Mock(side_effect=access_denied)
    monkeypatch.setattr(Base.metadata, "create_all", create_all)

    try:
        with pytest.raises(OperationalError) as raised:
            db_connection.init_db(engine)
    finally:
        engine.dispose()

    assert raised.value is access_denied
    assert create_all.call_count == 1


def test_init_db_preserves_existing_user_data():
    engine = build_engine("sqlite:///:memory:")
    try:
        db_connection.init_db(engine)
        with Session(engine) as db:
            db.add(
                User(
                    username="preserved_user",
                    email="preserved@example.test",
                    password_hash="existing-hash",
                )
            )
            db.commit()

        db_connection.init_db(engine)

        with Session(engine) as db:
            user = db.query(User).filter_by(username="preserved_user").one()
            assert user.password_hash == "existing-hash"
    finally:
        engine.dispose()
