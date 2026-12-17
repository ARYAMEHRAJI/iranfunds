"""آزمون‌های بدون اینترنت برای دریافت تاریخچه صندوق‌ها."""
from iranfunds import sync


def test_history_sync_saves_aum_and_returns(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    with database.connect() as db:
        db.execute(
            "INSERT INTO funds (investats_id, name) VALUES (?, ?)",
            ("fund:1", "صندوق آزمایشی"),
        )

    def fake_get_json(endpoint, params=None):
        if endpoint.endswith("/aum"):
            row = {
                "date": "2026-12-01", "investats_id": "fund:1",
                "redemption_nav": 1200, "units": 100, "aum": 120000,
                "aum_usd": 3, "nav_return": 0.01, "net_fund_flow": 500,
            }
        else:
            row = {
                "date": "2026-12-01", "investats_id": "fund:1",
                "return_1d": 1, "return_7d": 2, "return_30d": 3,
                "return_90d": 4, "return_180d": 5, "return_365d": 6,
                "return_since_inception": None,
            }
        return {"data": [row], "meta": {"has_more": False, "next_offset": None}}

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    aum = sync.sync_fund_history("aum", "2026-12-01", "2026-12-31")
    returns = sync.sync_fund_history("returns", "2026-12-01", "2026-12-31")

    assert aum["saved"] == 1
    assert returns["saved"] == 1
    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM fund_aum").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM fund_returns").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM api_raw_data").fetchone()[0] == 2


def test_history_sync_reports_unknown_funds(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    monkeypatch.setattr(
        sync, "get_json",
        lambda endpoint, params=None: {
            "data": [{
                "date": "2026-12-01", "investats_id": "fund:missing",
                "aum": 100,
            }],
            "meta": {"has_more": False, "next_offset": None},
        },
    )

    result = sync.sync_fund_history("aum", "2026-12-01", "2026-12-31")
    assert result["status"] == "partial"
    assert result["saved"] == 0
    assert result["unmatched"] == 1
