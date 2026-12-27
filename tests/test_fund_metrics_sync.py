"""آزمون‌های بدون اینترنت برای آخرین ریسک و تخصیص دارایی صندوق‌ها."""
from iranfunds import sync
import pytest


def add_fund(database):
    with database.connect() as db:
        db.execute(
            "INSERT INTO funds (investats_id, name) VALUES (?, ?)",
            ("fund:1", "صندوق آزمایشی"),
        )


def test_latest_fund_metrics_are_saved(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)

    def fake_latest(endpoint, fund_ids):
        if endpoint.endswith("/alpha-beta"):
            row = {"investats_id": "fund:1", "date": "2026-12-08",
                   "alpha_pct": 12.5, "beta": 1.2}
        elif endpoint.endswith("/sector-beta"):
            row = {"investats_id": "fund:1", "date": "2026-12-08",
                   "alpha_pct": 8.5, "beta": 0.9,
                   "industry": "فلزات اساسی", "industry_id": 20}
        else:
            row = {"investats_id": "fund:1", "date": "2026-12-08",
                   "stock_pct": 60, "bond_pct": 10, "deposit_pct": 20,
                   "cash_pct": 5, "other_pct": 5, "top5_pct": 30}
        return [row], []

    monkeypatch.setattr(sync, "_fetch_latest_fund_rows", fake_latest)

    alpha = sync.sync_fund_metrics("alpha_beta")
    sector = sync.sync_fund_metrics("sector_beta")
    allocation = sync.sync_fund_metrics("asset_allocation")

    assert alpha["status"] == sector["status"] == allocation["status"] == "success"
    assert alpha["saved"] == sector["saved"] == allocation["saved"] == 1

    with database.connect() as db:
        risk = db.execute(
            """SELECT benchmark_type, alpha_pct, beta, industry_id, industry_name
               FROM fund_risk_metrics ORDER BY benchmark_type"""
        ).fetchall()
        assert risk == [
            ("industry", 8.5, 0.9, 20, "فلزات اساسی"),
            ("market", 12.5, 1.2, None, None),
        ]
        allocation_row = db.execute(
            """SELECT stock_pct, bond_pct, deposit_pct, cash_pct,
                      other_pct, top5_pct FROM fund_asset_allocations"""
        ).fetchone()
        assert allocation_row == (60, 10, 20, 5, 5, 30)
        assert db.execute("SELECT COUNT(*) FROM api_raw_data").fetchone()[0] == 0


def test_fund_metrics_only_accept_latest_snapshot(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)
    monkeypatch.setattr(sync, "_fetch_latest_fund_rows", lambda endpoint, ids: ([], []))

    with pytest.raises(ValueError, match="فقط آخرین snapshot"):
        sync.sync_fund_metrics("alpha_beta", "2026-12-01", "2026-12-31")


def test_fund_metrics_report_partial_snapshot_errors(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)
    monkeypatch.setattr(
        sync, "_fetch_latest_fund_rows",
        lambda endpoint, ids: ([], ["fund:1: خطای دریافت"]),
    )

    result = sync.sync_fund_metrics("alpha_beta")

    assert result["status"] == "partial"
    assert result["saved"] == 0
    assert result["failed_funds"] == 1
