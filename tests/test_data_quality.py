import sqlite3

from iranfunds.report import check_data_quality


def test_data_quality_finds_blank_values_and_duplicate_keys(tmp_path):
    path = tmp_path / "quality.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE funds (investats_id TEXT, name TEXT)")
        db.executemany(
            "INSERT INTO funds VALUES (?, ?)",
            [("F1", "صندوق اول"), ("F1", " "), ("F2", "صندوق دوم")],
        )

    result = check_data_quality(path)
    assert result["empty_fields"] == [
        {"table": "funds", "column": "name", "count": 1}
    ]
    assert result["duplicates"] == [
        {"table": "funds", "columns": ["investats_id"], "count": 1}
    ]
    assert result["is_clean"] is False


def test_data_quality_passes_clean_database(tmp_path):
    path = tmp_path / "clean.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE funds (investats_id TEXT, name TEXT)")
        db.execute("INSERT INTO funds VALUES ('F1', 'صندوق اول')")

    result = check_data_quality(path)
    assert result["empty_fields"] == []
    assert result["duplicates"] == []
    assert result["foreign_key_errors"] == []
    assert result["is_clean"] is True
