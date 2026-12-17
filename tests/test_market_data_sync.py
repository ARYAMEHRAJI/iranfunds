"""آزمون‌های بدون اینترنت برای داده‌های بازار."""
from iranfunds import sync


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


def test_bubble_reports_partial_when_page_limit_is_reached(tmp_path, monkeypatch):
    import iranfunds.database as database
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)

    def fake(endpoint, params=None):
        return {"data": [], "meta": {"has_more": True, "next_offset": 500}}

    monkeypatch.setattr(sync, "get_json", fake)
    result = sync.sync_market_data("price_bubble", "2026-12-01", "2026-12-31", max_pages=1)
    assert result["status"] == "partial"
