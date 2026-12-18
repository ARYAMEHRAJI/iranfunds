import sqlite3

from iranfunds.report import check_database


def test_database_health_is_ok(tmp_path):
    path = tmp_path / "healthy.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY)")
        db.execute("INSERT INTO sample VALUES (1)")

    result = check_database(path)
    assert result["integrity"] == "ok"
    assert result["foreign_key_errors"] == []
    assert result["is_healthy"] is True


def test_database_health_finds_foreign_key_errors(tmp_path):
    path = tmp_path / "broken.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE parent (id INTEGER PRIMARY KEY)")
        db.execute(
            "CREATE TABLE child (parent_id INTEGER REFERENCES parent(id))"
        )
        db.execute("INSERT INTO child VALUES (99)")

    result = check_database(path)
    assert result["integrity"] == "ok"
    assert len(result["foreign_key_errors"]) == 1
    assert result["is_healthy"] is False
