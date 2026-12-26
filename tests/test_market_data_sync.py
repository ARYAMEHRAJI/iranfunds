"""آزمون‌های بدون اینترنت برای داده‌های بازار."""
from iranfunds import sync
import pytest


def add_fund(database):
    with database.connect() as db:
        db.execute("INSERT INTO funds (investats_id, name) VALUES ('fund:1', 'آزمایشی')")
        db.execute("""INSERT INTO assets (investats_id, asset_type, name)
                      VALUES ('fund:1', 'fund', 'آزمایشی')""")


def test_price_bubble_is_saved(tmp_path, monkeypatch):
    import iranfunds.database as database
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)

    def fake(endpoint, params=None):
        assert endpoint == "/api/v2/funds/price-bubble"
        return {"data": [{"investats_id": "fund:1", "date": "2026-12-10", "bubble": 1.5}],
                "meta": {"has_more": False}}

    monkeypatch.setattr(sync, "get_json", fake)
    result = sync.sync_market_data("price_bubble", "2026-12-01", "2026-12-31")
    assert result["saved"] == 1
    with database.connect() as db:
        assert db.execute("SELECT bubble_pct FROM fund_price_bubbles").fetchone()[0] == 1.5


def test_ohlcv_value_is_saved(tmp_path, monkeypatch):
    import iranfunds.database as database
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)

    def fake(endpoint, params=None):
        assert endpoint == "/api/v2/ohlcv"
        assert params["interval"] == "1d"
        return {"data": [{"investats_id": "fund:1", "date": "2026-12-10",
                          "volume": 1000, "volume_value": 250000}],
                "meta": {"has_more": False}}

    monkeypatch.setattr(sync, "get_json", fake)
    result = sync.sync_market_data("ohlcv", "2026-12-01", "2026-12-31")
    assert result["saved"] == 1
    with database.connect() as db:
        row = db.execute("SELECT volume, volume_value FROM asset_ohlcv").fetchone()
        assert row == (1000, 250000)


def test_live_cash_flow_is_saved(tmp_path, monkeypatch):
    import iranfunds.database as database
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)

    def fake(endpoint, params=None):
        assert endpoint == "/api/v2/cash-flow/assets/live"
        return {"data": [{"investats_id": "fund:1", "date": "2026-12-10",
                          "updated_at": "2026-12-10T10:00:00Z",
                          "individual_cash_flow": 500}],
                "meta": {"has_more": False}}

    monkeypatch.setattr(sync, "get_json", fake)
    result = sync.sync_market_data("cash_flow_live")
    assert result["saved"] == 1
    with database.connect() as db:
        assert db.execute("SELECT individual_cash_flow FROM asset_cash_flows_live").fetchone()[0] == 500


def test_live_ohlcv_does_not_send_interval(tmp_path, monkeypatch):
    import iranfunds.database as database
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)

    def fake(endpoint, params=None):
        assert endpoint == "/api/v2/ohlcv/live"
        assert "interval" not in params
        return {"data": [{"investats_id": "fund:1", "date": "2026-12-10",
                          "volume_value": 900, "updated_at": "2026-12-10T10:00:00Z"}],
                "meta": {"has_more": False}}

    monkeypatch.setattr(sync, "get_json", fake)
    result = sync.sync_market_data("ohlcv_live")
    assert result["saved"] == 1



def test_bubble_fetches_all_pages(tmp_path, monkeypatch):
    import iranfunds.database as database
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)
    calls = []

    def fake(endpoint, params=None):
        calls.append(params["offset"])
        if params["offset"] == 0:
            return {"data": [], "meta": {"has_more": True, "next_offset": 500}}
        return {"data": [], "meta": {"has_more": False, "next_offset": None}}

    monkeypatch.setattr(sync, "get_json", fake)
    result = sync.sync_market_data("price_bubble", "2026-12-01", "2026-12-31", max_pages=1)
    assert result["status"] == "success"
    assert calls == [0, 500]
@pytest.mark.parametrize("kind", ["price_bubble", "gold_bubble", "silver_bubble", "ohlcv"])
def test_historical_market_range_is_not_requested_twice(tmp_path, monkeypatch, kind):
    import iranfunds.database as database
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)
    calls = []

    def fake(endpoint, params=None):
        calls.append(endpoint)
        return {"data": [{"investats_id": "fund:1", "date": "2026-12-10",
                          "bubble": 1.2, "volume_value": 100}],
                "meta": {"has_more": False}}

    monkeypatch.setattr(sync, "get_json", fake)
    first = sync.sync_market_data(kind, "2026-12-01", "2026-12-31")
    second = sync.sync_market_data(kind, "2026-12-01", "2026-12-31")

    assert first["status"] == "success"
    assert second["status"] == "skipped"
    assert len(calls) == 1
    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM api_sync_coverage").fetchone()[0] == 1


@pytest.mark.parametrize("kind", ["price_bubble", "gold_bubble", "silver_bubble", "ohlcv"])

@pytest.mark.parametrize("kind", ["price_bubble", "gold_bubble", "silver_bubble", "ohlcv"])
def test_historical_market_range_follows_all_pages_and_marks_complete(
    tmp_path, monkeypatch, kind
):
    import iranfunds.database as database
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)
    calls = []

    def fake(endpoint, params=None):
        calls.append(params["offset"])
        if params["offset"] == 0:
            return {"data": [], "meta": {"has_more": True, "next_offset": 500}}
        return {"data": [], "meta": {"has_more": False, "next_offset": None}}

    monkeypatch.setattr(sync, "get_json", fake)
    first = sync.sync_market_data(kind, "2026-12-01", "2026-12-31", max_pages=1)
    second = sync.sync_market_data(kind, "2026-12-01", "2026-12-31", max_pages=1)

    assert first["status"] == "success"
    assert second["status"] == "skipped"
    assert calls == [0, 500]
def test_unmatched_historical_market_rows_are_ignored(tmp_path, monkeypatch):
    import iranfunds.database as database
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)
    calls = []

    def fake(endpoint, params=None):
        calls.append(endpoint)
        return {"data": [{"investats_id": "unknown:1", "date": "2026-12-10"}],
                "meta": {"has_more": False}}

    monkeypatch.setattr(sync, "get_json", fake)
    first = sync.sync_market_data("price_bubble", "2026-12-01", "2026-12-31")
    second = sync.sync_market_data("price_bubble", "2026-12-01", "2026-12-31")

    assert first["status"] == "success"
    assert second["status"] == "skipped"
    assert len(calls) == 1
    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM api_sync_coverage").fetchone()[0] == 1


@pytest.mark.parametrize("kind", [
    "price_bubble_live", "gold_bubble_live", "silver_bubble_live",
    "ohlcv_live", "cash_flow_live",
])
def test_live_market_data_is_never_covered_or_skipped(tmp_path, monkeypatch, kind):
    import iranfunds.database as database
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)
    calls = []

    def fake(endpoint, params=None):
        calls.append(endpoint)
        return {"data": [{"investats_id": "fund:1", "date": "2026-12-10",
                          "bubble": 1.0, "volume_value": 100,
                          "individual_cash_flow": 50}],
                "meta": {"has_more": False}}

    monkeypatch.setattr(sync, "get_json", fake)
    first = sync.sync_market_data(kind)
    second = sync.sync_market_data(kind)

    assert first["status"] == "success"
    assert second["status"] == "success"
    assert len(calls) == 2
    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM api_sync_coverage").fetchone()[0] == 0
