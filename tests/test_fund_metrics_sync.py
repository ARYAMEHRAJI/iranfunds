"""آزمون‌های بدون اینترنت برای ریسک و تخصیص دارایی صندوق‌ها."""
from iranfunds import sync


def add_fund(database):
    with database.connect() as db:
        db.execute(
            "INSERT INTO funds (investats_id, name) VALUES (?, ?)",
            ("fund:1", "صندوق آزمایشی"),
        )


def test_fund_risk_and_allocation_are_saved(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)

    def fake_get_json(endpoint, params=None):
        row = {"date": "2026-12-08", "investats_id": "fund:1"}
        if endpoint.endswith("/alpha-beta"):
            row.update({"alpha_pct": 12.5, "beta": 1.2})
        elif endpoint.endswith("/sector-beta"):
            row.update({
                "alpha_pct": 8.5, "beta": 0.9,
                "industry": "فلزات اساسی", "industry_id": metal_id,
            })
        else:
            row.update({
                "stock_pct": 60, "bond_pct": 10, "deposit_pct": 20,
                "cash_pct": 5, "other_pct": 5, "top5_pct": 30,
            })
        return {"data": [row], "meta": {"has_more": False, "next_offset": None}}

    metal_id = 20
    monkeypatch.setattr(sync, "get_json", fake_get_json)
    alpha = sync.sync_fund_metrics("alpha_beta", "2026-12-01", "2026-12-31")
    sector = sync.sync_fund_metrics("sector_beta", "2026-12-01", "2026-12-31")
    allocation = sync.sync_fund_metrics(
        "asset_allocation", "2026-12-01", "2026-12-31"
    )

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
        assert db.execute("SELECT COUNT(*) FROM api_raw_data").fetchone()[0] == 3


def test_fund_metrics_reports_unknown_fund(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    monkeypatch.setattr(
        sync, "get_json",
        lambda endpoint, params=None: {
            "data": [{
                "date": "2026-12-08", "investats_id": "fund:missing",
                "alpha_pct": 1, "beta": 1,
            }],
            "meta": {"has_more": False, "next_offset": None},
        },
    )
    result = sync.sync_fund_metrics(
        "alpha_beta", "2026-12-01", "2026-12-31"
    )
    assert result["status"] == "partial"
    assert result["saved"] == 0
    assert result["unmatched"] == 1
