from database.db_connection import build_engine


def test_generic_mysql_url_uses_pymysql_driver():
    engine = build_engine("mysql://user:password@example.com:4000/travel")
    try:
        assert engine.dialect.driver == "pymysql"
    finally:
        engine.dispose()
