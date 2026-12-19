import sqlite3

from iranfunds.report import get_data_coverage


def test_data_coverage_reports_existing_and_missing_tables(tmp_path):
    path = tmp_path / "coverage.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE fund_nav (profile_id INTEGER, nav_date TEXT)")
        db.execute("INSERT INTO fund_nav VALUES (1, '2026-01-01')")

    report = get_data_coverage(path)
    nav = next(item for item in report if item["section"] == "تاریخچه روزانه NAV")
    metadata = next(
        item for item in report if item["section"] == "مشخصات صندوق‌ها"
    )

    assert nav["is_available"] is True
    assert nav["has_data"] is True
    assert nav["status"] == "complete"
    assert nav["tables"]["fund_nav"] == 1
    assert metadata["is_available"] is False
    assert metadata["has_data"] is False
    assert metadata["status"] == "missing_table"
    assert metadata["tables"]["funds"] is None


def test_data_coverage_does_not_require_existing_database_tables(tmp_path):
    path = tmp_path / "empty.db"
    with sqlite3.connect(path):
        pass

    report = get_data_coverage(path)
    assert len(report) == 14
    assert all(item["is_available"] is False for item in report)
    assert all(item["status"] == "missing_table" for item in report)



def test_data_coverage_marks_existing_empty_table(tmp_path):
    path = tmp_path / "empty_table.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE fund_nav (profile_id INTEGER, nav_date TEXT)")

    report = get_data_coverage(path)
    nav = next(item for item in report if item["section"] == "تاریخچه روزانه NAV")
    assert nav["is_available"] is True
    assert nav["has_data"] is False
    assert nav["status"] == "empty"
