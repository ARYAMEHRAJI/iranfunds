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
@pytest.mark.parametrize("kind", ["price_bubble", "gold_bubble", "silver_bubble"])
def test_historical_market_range_is_not_requested_twice(tmp_path, monkeypatch, kind):
    import iranfunds.database as database
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)
    calls = []

    def fake(endpoint, params=None):
        calls.append(endpoint)
        return {"data": [{"investats_id": "fund:1", "date": "2026-12-10",
                          "bubble": 1.2}],
                "meta": {"has_more": False}}

    monkeypatch.setattr(sync, "get_json", fake)
    first = sync.sync_market_data(kind, "2026-12-01", "2026-12-31")
    second = sync.sync_market_data(kind, "2026-12-01", "2026-12-31")

    assert first["status"] == "success"
    assert second["status"] == "skipped"
    assert len(calls) == 1
    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM api_sync_coverage").fetchone()[0] == 1


@pytest.mark.parametrize("kind", ["price_bubble", "gold_bubble", "silver_bubble"])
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
    "cash_flow_live",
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
                          "bubble": 1.0,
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



def test_portfolio_turnover_requests_only_latest_row_per_fund(tmp_path, monkeypatch):
    import iranfunds.database as database
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    with database.connect() as db:
        db.execute("INSERT INTO funds (investats_id, name) VALUES ('fund:1', 'صندوق یک')")
        db.execute("INSERT INTO funds (investats_id, name) VALUES ('fund:2', 'صندوق دو')")

    calls = []

    def fake(endpoint, params=None):
        calls.append(dict(params))
        assert endpoint == "/api/v2/funds/portfolio-turnover"
        assert params["limit"] == 1
        assert params["offset"] == 0
        assert params["sort"] == "-date"
        assert isinstance(params["investats_id"], str)
        return {
            "data": [{
                "investats_id": params["investats_id"],
                "date": "2026-12-20",
                "publish_date": "2026-12-22",
                "turnover_pct": 4.5,
            }],
            # حتی اگر API صفحه بعدی داشته باشد، برای snapshot نباید سراغ آن برویم.
            "meta": {"has_more": True, "next_offset": 1},
        }

    monkeypatch.setattr(sync, "get_json", fake)
    result = sync.sync_fund_portfolio_data("turnover", page_size=5000)

    assert result["status"] == "success"
    assert result["rows"] == 2
    assert result["saved"] == 2
    assert result["pages"] == 2
    assert len(calls) == 2
    assert {call["investats_id"] for call in calls} == {"fund:1", "fund:2"}
    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM fund_portfolio_turnover").fetchone()[0] == 2


def test_portfolio_turnover_stops_if_api_ignores_limit_one(tmp_path, monkeypatch):
    import iranfunds.database as database
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    with database.connect() as db:
        db.execute("INSERT INTO funds (investats_id, name) VALUES ('fund:1', 'صندوق یک')")

    def fake(endpoint, params=None):
        assert params["limit"] == 1
        return {
            "data": [
                {"investats_id": "fund:1", "date": "2026-12-20"},
                {"investats_id": "fund:1", "date": "2026-11-20"},
            ],
            "meta": {"has_more": True, "next_offset": 2},
        }

    monkeypatch.setattr(sync, "get_json", fake)
    result = sync.sync_fund_portfolio_data("turnover", page_size=5000)

    assert result["status"] == "partial"
    assert result["failed_funds"] == 1
    assert "limit=1" in result["errors"][0]
    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM fund_portfolio_turnover").fetchone()[0] == 0
