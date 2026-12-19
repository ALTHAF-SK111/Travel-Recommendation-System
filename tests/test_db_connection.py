from unittest.mock import Mock

import certifi

import database.db_connection as db_connection
from database.db_connection import build_engine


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
