"""آزمون بدون اینترنت برای تاریخچه AUM صندوق‌ها."""
from iranfunds import sync


def test_aum_history_is_saved(tmp_path, monkeypatch):
    import iranfunds.database as database
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    with database.connect() as db:
        db.execute("INSERT INTO funds (investats_id, name) VALUES (?, ?)", ("fund:1", "صندوق آزمایشی"))

    def fake_get_json(endpoint, params=None):
        assert endpoint == "/api/v2/funds/aum"
        return {"data": [{
            "date": "2026-12-01", "investats_id": "fund:1",
            "redemption_nav": 1200, "units": 100, "aum": 120000,
            "aum_usd": 3, "nav_return": 0.01, "net_fund_flow": 500,
        }], "meta": {"has_more": False}}

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    result = sync.sync_fund_history("aum", "2026-12-01", "2026-12-31")
    assert result["saved"] == 1
    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM fund_aum").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM api_raw_data").fetchone()[0] == 1


def test_aum_history_reports_unknown_funds(tmp_path, monkeypatch):
    import iranfunds.database as database
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    monkeypatch.setattr(sync, "get_json", lambda *a, **k: {
        "data": [{"date": "2026-12-01", "investats_id": "fund:missing", "aum": 100}],
        "meta": {"has_more": False},
    })
    result = sync.sync_fund_history("aum", "2026-12-01", "2026-12-31")
    assert result["status"] == "partial"
    assert result["saved"] == 0
    assert result["unmatched"] == 1
