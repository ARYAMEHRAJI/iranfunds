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
        item for item in report
        if item["section"] == "مشخصات صندوق‌ها و دسته‌بندی‌ها"
    )

    assert nav["is_available"] is True
    assert nav["tables"]["fund_nav"] == 1
    assert metadata["is_available"] is False
    assert metadata["tables"]["funds"] is None


def test_data_coverage_does_not_require_existing_database_tables(tmp_path):
    path = tmp_path / "empty.db"
    with sqlite3.connect(path):
        pass

    report = get_data_coverage(path)
    assert len(report) == 13
    assert all(item["is_available"] is False for item in report)
