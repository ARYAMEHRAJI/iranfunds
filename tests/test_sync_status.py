import sqlite3

from iranfunds.report import get_sync_status


def test_sync_status_returns_latest_run_per_endpoint(tmp_path):
    path = tmp_path / "sync.db"
    with sqlite3.connect(path) as db:
        db.execute(
            """CREATE TABLE api_sync_log (
                id INTEGER PRIMARY KEY,
                endpoint TEXT,
                started_at TEXT,
                finished_at TEXT,
                status TEXT,
                rows_received INTEGER,
                error_message TEXT
            )"""
        )
        db.executemany(
            "INSERT INTO api_sync_log VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (1, "/funds", "2026-01-01 10:00:00", "2026-01-01 10:01:00",
                 "success", 20, None),
                (2, "/funds", "2026-01-02 10:00:00", "2026-01-02 10:01:00",
                 "partial", 10, None),
                (3, "/assets", "2026-01-02 11:00:00", "2026-01-02 11:01:00",
                 "failed", 0, "خطای آزمایشی"),
            ],
        )

    rows = get_sync_status(path)
    assert len(rows) == 2
    assert rows[0]["endpoint"] == "/assets"
    assert rows[0]["status"] == "failed"
    assert rows[0]["error_message"] == "خطای آزمایشی"
    assert rows[1]["endpoint"] == "/funds"
    assert rows[1]["status"] == "partial"
    assert rows[1]["rows_received"] == 10


def test_sync_status_without_log_table_is_empty(tmp_path):
    path = tmp_path / "empty.db"
    sqlite3.connect(path).close()
    assert get_sync_status(path) == []
