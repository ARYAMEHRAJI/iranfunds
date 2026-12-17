"""آزمون‌های بدون اینترنت برای اطلاعات تخصصی صندوق‌ها."""
from iranfunds import sync


def setup_database(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    with database.connect() as db:
        db.execute(
            "INSERT INTO funds (investats_id, name) VALUES (?, ?)",
            ("fund:1", "صندوق آزمایشی"),
        )
    return database


def test_leverage_and_leveraged_units(tmp_path, monkeypatch):
    database = setup_database(tmp_path, monkeypatch)

    def fake_get_json(endpoint, params=None):
        if endpoint.endswith("/leverage"):
            return {"data": [{
                "date": "2026-12-08", "investats_id": "fund:1",
                "close": 12000, "bubble": 2.5,
                "nominal_leverage_ratio": 2, "inherent_leverage_ratio": 1.8,
                "actual_leverage_ratio": 1.9,
            }], "meta": {"has_more": False}}
        assert endpoint.endswith("/leveraged-units")
        return {"data": [{
            "date": "2026-12-08", "investats_id": "fund:1",
            "base_redemption_nav": 1000, "base_units": 100,
            "base_net_assets": 100000, "leveraged_redemption_nav": 2000,
            "leveraged_subscription_nav": 2100, "leveraged_units": 50,
            "leveraged_net_assets": 100000,
        }], "meta": {"has_more": False}}

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    a = sync.sync_fund_special_data("leverage", "2026-12-01", "2026-12-31")
    b = sync.sync_fund_special_data("leveraged_units", "2026-12-01", "2026-12-31")
    assert a["saved"] == b["saved"] == 1
    with database.connect() as db:
        assert db.execute(
            "SELECT bubble_pct, actual_leverage_ratio FROM fund_leverage"
        ).fetchone() == (2.5, 1.9)
        assert db.execute(
            "SELECT base_units, leveraged_units FROM fund_leveraged_units"
        ).fetchone() == (100, 50)


def test_capacity_and_fixed_income_reserve(tmp_path, monkeypatch):
    database = setup_database(tmp_path, monkeypatch)

    def fake_get_json(endpoint, params=None):
        if endpoint.endswith("/issuance-capacity"):
            return {"data": [{
                "date": "2026-12-08", "investats_id": "fund:1",
                "invested_units": 900, "remained_units": 100,
                "issuance_capacity_pct": 10,
            }], "meta": {"has_more": False}}
        assert endpoint.endswith("/fixed-income-reserve")
        return {"data": [{
            "date": "2026-12-08", "investats_id": "fund:1", "reserve": 0.04,
        }], "meta": {"has_more": False}}

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    a = sync.sync_fund_special_data(
        "issuance_capacity", "2026-12-01", "2026-12-31"
    )
    b = sync.sync_fund_special_data(
        "fixed_income_reserve", "2026-12-01", "2026-12-31"
    )
    assert a["saved"] == b["saved"] == 1
    with database.connect() as db:
        assert db.execute(
            "SELECT invested_units, remained_units, issuance_capacity_pct FROM fund_issuance_capacity"
        ).fetchone() == (900, 100, 10)
        assert db.execute(
            "SELECT reserve FROM fund_fixed_income_reserve"
        ).fetchone() == (0.04,)


def test_gold_and_silver_bubbles_are_kept_separate(tmp_path, monkeypatch):
    database = setup_database(tmp_path, monkeypatch)

    def fake_get_json(endpoint, params=None):
        if endpoint.endswith("/gold-bubble"):
            return {"data": [{
                "date": "2026-12-08", "investats_id": "fund:1",
                "close": 12000, "redemption_nav": 11800,
                "gold_coin_bubble": 1.2, "gold_bar_bubble": 0.8,
                "coin_weight_pct": 40, "bar_weight_pct": 30,
                "price_bubble": 1.7, "inherent_bubble": 0.9,
                "total_bubble": 2.6,
            }], "meta": {"has_more": False}}
        assert endpoint.endswith("/silver-bubble")
        return {"data": [{
            "date": "2026-12-08", "investats_id": "fund:1",
            "close": 12000, "redemption_nav": 11800,
            "silver_bar_bubble": 1.4, "silver_weight_pct": 95,
            "price_bubble": 1.7, "inherent_bubble": 1.3,
            "total_bubble": 3,
        }], "meta": {"has_more": False}}

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    gold = sync.sync_fund_special_data("gold_bubble", "2026-12-01", "2026-12-31")
    silver = sync.sync_fund_special_data("silver_bubble", "2026-12-01", "2026-12-31")
    assert gold["saved"] == silver["saved"] == 1
    with database.connect() as db:
        rows = db.execute(
            """SELECT metal_type, coin_bubble, bar_bubble, silver_bubble
               FROM fund_metal_bubbles ORDER BY metal_type"""
        ).fetchall()
        assert rows == [("gold", 1.2, 0.8, None), ("silver", None, None, 1.4)]


def test_price_bubble_and_latest_metal_weights(tmp_path, monkeypatch):
    database = setup_database(tmp_path, monkeypatch)

    def fake_get_json(endpoint, params=None):
        if endpoint.endswith("/price-bubble"):
            return {"data": [{
                "date": "2026-12-08", "investats_id": "fund:1", "bubble": -0.5,
            }], "meta": {"has_more": False}}
        assert endpoint.endswith("/metal-weights")
        assert "start_date" not in params
        return {"data": [{
            "investats_id": "fund:1", "gold_coin_pct": 60,
            "gold_bar_pct": 30, "silver_pct": 10,
        }], "meta": {"has_more": False}}

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    a = sync.sync_fund_special_data("price_bubble", "2026-12-01", "2026-12-31")
    b = sync.sync_fund_special_data("metal_weights")
    assert a["saved"] == b["saved"] == 1
    with database.connect() as db:
        assert db.execute(
            "SELECT bubble_pct FROM fund_price_bubbles"
        ).fetchone() == (-0.5,)
        assert db.execute(
            "SELECT gold_coin_pct, gold_bar_pct, silver_pct FROM fund_metal_weights"
        ).fetchone() == (60, 30, 10)


def test_unknown_fund_is_not_saved(tmp_path, monkeypatch):
    database = setup_database(tmp_path, monkeypatch)
    monkeypatch.setattr(
        sync, "get_json",
        lambda endpoint, params=None: {
            "data": [{
                "date": "2026-12-08", "investats_id": "fund:unknown",
                "bubble": 1,
            }],
            "meta": {"has_more": False},
        },
    )
    result = sync.sync_fund_special_data(
        "price_bubble", "2026-12-01", "2026-12-31"
    )
    assert result["status"] == "partial"
    assert result["saved"] == 0
    assert result["unmatched"] == 1
