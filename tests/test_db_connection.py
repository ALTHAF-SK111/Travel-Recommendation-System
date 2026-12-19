from unittest.mock import Mock

import certifi
import pytest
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
