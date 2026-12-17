from iranfunds.database import initialize, connect


def test_database_schema_creates_tables(tmp_path, monkeypatch):
    import iranfunds.database as database
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    initialize()
    with connect() as db:
        names = {row[0] for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
    assert {"funds", "fund_nav", "api_raw_data", "api_sync_log"} <= names
