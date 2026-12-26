"""آزمون‌های بدون اینترنت برای پرتفوی و معاملات صندوق‌ها."""
from iranfunds import sync


def add_fund(database):
    with database.connect() as db:
        db.execute(
            "INSERT INTO funds (investats_id, name) VALUES (?, ?)",
            ("fund:1", "صندوق آزمایشی"),
        )


def setup_database(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)
    return database


def test_portfolio_snapshot_is_saved_and_updated(tmp_path, monkeypatch):
    database = setup_database(tmp_path, monkeypatch)
    value = {"weight": 25}
    calls = []

    def fake_get_json(endpoint, params=None):
        calls.append(params)
        assert endpoint == "/api/v2/funds/portfolio"
        assert params["investats_id"] == ["fund:1"]
        return {
            "data": [{
                "date": "2026-11-21", "publish_date": "2026-11-23",
                "investats_id": "fund:1", "holding": "ملی صنایع مس ایران",
                "holding_symbol": "فملی", "holding_investats_id": "tse:123",
                "holding_group": "فلزات اساسی", "previous_quantity": 100,
                "purchased_quantity": 20, "purchase_cost": 2000,
                "sold_quantity": 5, "sale_proceeds": 600, "quantity": 115,
                "market_price": 120, "cost": 11000, "market_value": 13800,
                "weight": value["weight"],
            }],
            "meta": {"has_more": False},
        }

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    first = sync.sync_fund_portfolio_data(
        "portfolio", "2026-11-01", "2026-11-30"
    )
    value["weight"] = 30
    second = sync.sync_fund_portfolio_data(
        "portfolio", "2026-11-01", "2026-11-30"
    )

    assert first["saved"] == 1
    assert second["status"] == "skipped"
    assert len(calls) == 1
    with database.connect() as db:
        row = db.execute(
            "SELECT holding_key, quantity, weight FROM fund_portfolio"
        ).fetchone()
        assert row == ("tse:123", 115, 25)
        assert db.execute("SELECT COUNT(*) FROM fund_portfolio").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM api_raw_data").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM api_sync_coverage").fetchone()[0] == 1


def test_portfolio_turnover_and_unmatched_fund(tmp_path, monkeypatch):
    database = setup_database(tmp_path, monkeypatch)

    def fake_get_json(endpoint, params=None):
        assert endpoint == "/api/v2/funds/portfolio-turnover"
        return {
            "data": [
                {
                    "date": "2026-11-21", "investats_id": "fund:1",
                    "purchases": 1000, "sales": 700, "net_purchases": 300,
                    "holdings": 20, "holdings_bought": 5, "holdings_sold": 3,
                    "portfolio_value": 10000, "turnover_pct": 10,
                    "gross_turnover_pct": 17,
                },
                {
                    "date": "2026-11-21", "investats_id": "fund:missing",
                    "purchases": 1,
                },
            ],
            "meta": {"has_more": False},
        }

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    result = sync.sync_fund_portfolio_data(
        "turnover", "2026-11-01", "2026-11-30"
    )
    assert result["status"] == "success"
    assert result["saved"] == 1
    assert result["unmatched"] == 1
    with database.connect() as db:
        row = db.execute(
            "SELECT purchases, sales, turnover_pct FROM fund_portfolio_turnover"
        ).fetchone()
        assert row == (1000, 700, 10)


def test_portfolio_without_holding_identity_is_not_saved(tmp_path, monkeypatch):
    database = setup_database(tmp_path, monkeypatch)
    monkeypatch.setattr(
        sync, "get_json",
        lambda endpoint, params=None: {
            "data": [{
                "date": "2026-11-21", "investats_id": "fund:1",
                "holding": None, "holding_symbol": None,
                "holding_investats_id": None,
            }],
            "meta": {"has_more": False},
        },
    )
    result = sync.sync_fund_portfolio_data(
        "portfolio", "2026-11-01", "2026-11-30"
    )
    assert result["status"] == "success"
    assert result["saved"] == 0
    assert result["unmatched"] == 1



def test_turnover_completed_range_is_not_requested_twice(tmp_path, monkeypatch):
    database = setup_database(tmp_path, monkeypatch)
    calls = []

    def fake_get_json(endpoint, params=None):
        calls.append(params)
        return {
            "data": [{
                "date": "2026-11-21", "investats_id": "fund:1",
                "purchases": 1000, "sales": 700, "net_purchases": 300,
                "holdings": 20, "holdings_bought": 5, "holdings_sold": 3,
                "portfolio_value": 10000, "turnover_pct": 10,
                "gross_turnover_pct": 17,
            }],
            "meta": {"has_more": False},
        }

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    first = sync.sync_fund_portfolio_data(
        "turnover", "2026-11-01", "2026-11-30"
    )
    second = sync.sync_fund_portfolio_data(
        "turnover", "2026-11-01", "2026-11-30"
    )

    assert first["status"] == "success"
    assert second["status"] == "skipped"
    assert len(calls) == 1



def test_portfolio_range_follows_all_pages_and_marks_complete(tmp_path, monkeypatch):
    import iranfunds.database as database
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)
    calls = []

    def fake_get_json(endpoint, params=None):
        calls.append(params["offset"])
        if params["offset"] == 0:
            return {"data": [], "meta": {"has_more": True, "next_offset": 100}}
        return {"data": [], "meta": {"has_more": False, "next_offset": None}}

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    first = sync.sync_fund_portfolio_data("portfolio", "2026-11-01", "2026-11-30", max_pages=1)
    second = sync.sync_fund_portfolio_data("portfolio", "2026-11-01", "2026-11-30", max_pages=1)

    assert first["status"] == "success"
    assert second["status"] == "skipped"
    assert calls == [0, 100]
def test_turnover_unmatched_range_is_ignored(tmp_path, monkeypatch):
    database = setup_database(tmp_path, monkeypatch)
    calls = []

    def fake_get_json(endpoint, params=None):
        calls.append(params)
        return {
            "data": [{
                "date": "2026-11-21", "investats_id": "fund:missing",
                "purchases": 100,
            }],
            "meta": {"has_more": False},
        }

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    first = sync.sync_fund_portfolio_data("turnover", "2026-11-01", "2026-11-30")
    second = sync.sync_fund_portfolio_data("turnover", "2026-11-01", "2026-11-30")
    assert first["status"] == "success"
    assert second["status"] == "skipped"
    assert len(calls) == 1
    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM api_sync_coverage").fetchone()[0] == 1
