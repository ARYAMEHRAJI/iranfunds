import sqlite3

import pytest

from iranfunds.report import get_table_counts


def test_report_counts_rows_without_changing_database(tmp_path):
    path = tmp_path / "report.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE funds (id INTEGER)")
        db.executemany("INSERT INTO funds VALUES (?)", [(1,), (2,), (3,)])

    counts = get_table_counts(path)
    assert counts["funds"] == 3
    assert counts["assets"] is None


def test_report_does_not_create_missing_database(tmp_path):
    path = tmp_path / "missing.db"
    with pytest.raises(FileNotFoundError):
        get_table_counts(path)
    assert not path.exists()
