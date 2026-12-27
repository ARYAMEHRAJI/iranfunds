"""آزمون دریافت آخرین snapshot صندوق‌ها بدون صفحه‌بندی تاریخچه."""
from iranfunds import sync


def _prepare_db(tmp_path, monkeypatch):
    import iranfunds.database as database
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "latest.db")
    database.initialize()
    with database.connect() as db:
        db.execute("INSERT INTO funds (investats_id, name) VALUES ('fund:1', 'صندوق یک')")
        db.execute("INSERT INTO funds (investats_id, name) VALUES ('fund:2', 'صندوق دو')")
    return database


def _latest_response(fund_id):
    return {
        "data": [{
            "investats_id": fund_id, "date": "2026-12-25",
            "aum": 1000, "redemption_nav": 100, "units": 10,
            "aum_usd": 20, "nav_return": 1.5, "net_fund_flow": 5,
            "alpha_pct": 2.5, "beta": 0.8, "stock_pct": 30,
            "bond_pct": 40, "deposit_pct": 10, "cash_pct": 15,
            "other_pct": 5, "top5_pct": 50,
        }],
        "meta": {"has_more": True, "next_offset": 1},
    }


def _assert_latest_only_calls(calls):
    assert len(calls) == 2
    assert {call["investats_id"][0] for call in calls} == {"fund:1", "fund:2"}
    for call in calls:
        assert call["limit"] == 1
        assert call["offset"] == 0
        assert call["sort"] == "-date"


def test_aum_fetches_one_latest_row_per_fund(tmp_path, monkeypatch):
    database = _prepare_db(tmp_path, monkeypatch)
    calls = []
    def fake(endpoint, params=None):
        calls.append(dict(params))
        assert endpoint == "/api/v2/funds/aum"
        return _latest_response(params["investats_id"][0])
    monkeypatch.setattr(sync, "get_json", fake)
    result = sync.sync_fund_history("aum", page_size=5000)
    assert result["status"] == "success"
    assert result["rows"] == result["saved"] == 2
    _assert_latest_only_calls(calls)
    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM fund_aum").fetchone()[0] == 2


def test_alpha_beta_fetches_one_latest_row_per_fund(tmp_path, monkeypatch):
    database = _prepare_db(tmp_path, monkeypatch)
    calls = []
    def fake(endpoint, params=None):
        calls.append(dict(params))
        assert endpoint == "/api/v2/funds/alpha-beta"
        return _latest_response(params["investats_id"][0])
    monkeypatch.setattr(sync, "get_json", fake)
    result = sync.sync_fund_metrics("alpha_beta", page_size=5000)
    assert result["status"] == "success"
    assert result["rows"] == result["saved"] == 2
    _assert_latest_only_calls(calls)
    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM fund_risk_metrics").fetchone()[0] == 2


def test_asset_allocation_fetches_one_latest_row_per_fund(tmp_path, monkeypatch):
    database = _prepare_db(tmp_path, monkeypatch)
    calls = []
    def fake(endpoint, params=None):
        calls.append(dict(params))
        assert endpoint == "/api/v2/funds/asset-allocation"
        return _latest_response(params["investats_id"][0])
    monkeypatch.setattr(sync, "get_json", fake)
    result = sync.sync_fund_metrics("asset_allocation", page_size=5000)
    assert result["status"] == "success"
    assert result["rows"] == result["saved"] == 2
    _assert_latest_only_calls(calls)
    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM fund_asset_allocations").fetchone()[0] == 2


def test_latest_snapshot_fails_closed_if_api_ignores_limit_one(tmp_path, monkeypatch):
    database = _prepare_db(tmp_path, monkeypatch)
    def fake(endpoint, params=None):
        fund_id = params["investats_id"][0]
        row = _latest_response(fund_id)["data"][0]
        older = dict(row, date="2026-12-24")
        return {"data": [row, older], "meta": {"has_more": True, "next_offset": 2}}
    monkeypatch.setattr(sync, "get_json", fake)
    result = sync.sync_fund_metrics("alpha_beta")
    assert result["status"] == "partial"
    assert result["saved"] == 0
    assert result["failed_funds"] == 2
    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM fund_risk_metrics").fetchone()[0] == 0


def test_snapshot_functions_reject_historical_date_ranges():
    import pytest
    with pytest.raises(ValueError, match="تاریخچه"):
        sync.sync_fund_history("aum", start_date="2026-01-01", end_date="2026-12-01")
    with pytest.raises(ValueError, match="تاریخچه"):
        sync.sync_fund_metrics("alpha_beta", start_date="2026-01-01", end_date="2026-12-01")
