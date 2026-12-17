"""آزمون‌های بدون اینترنت برای ترکیب دارایی و صنایع صندوق‌ها."""
from iranfunds import sync


def add_profile(database):
    with database.connect() as db:
        db.execute(
            """INSERT INTO fund_website_profiles
               (registration_number, fund_subunit, fund_name)
               VALUES (?, ?, ?)""",
            (12147, "fund:1", "صندوق آزمایشی"),
        )


def test_asset_composition_is_saved(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_profile(database)
    monkeypatch.setattr(
        sync, "get_json",
        lambda endpoint, params=None: {
            "data": [{
                "date": "2026-12-13", "registration_number": 12147,
                "fund_subunit": "fund:1", "portfolio_stock_amount": 1000,
                "portfolio_stock_percentage": 80,
                "portfolio_fundUnit_amount": 50,
                "portfolio_fundUnit_percentage": 4, "sum_percentage": 100,
            }],
            "meta": {"has_more": False, "next_offset": None},
        },
    )

    result = sync.sync_fund_website_asset_composition(
        "2026-12-01", "2026-12-31"
    )
    assert result["saved"] == 1
    with database.connect() as db:
        row = db.execute(
            """SELECT portfolio_stock_amount, portfolio_fund_unit_amount,
                      portfolio_fund_unit_percentage
               FROM fund_website_asset_composition"""
        ).fetchone()
        assert row == (1000, 50, 4)


def test_detailed_composition_is_saved(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_profile(database)
    calls = []

    def fake_get_json(endpoint, params=None):
        calls.append((endpoint, params))
        return {
            "data": [{
                "date": "2026-12-13", "registration_number": 12147,
                "fund_subunit": "fund:1", "composition_type": "industry",
                "item_name": "استخراج ذغال سنگ", "item_percentage": 2.25,
                "item_amount": None,
            }],
            "meta": {"has_more": False, "next_offset": None},
        }

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    result = sync.sync_fund_website_composition(
        "detailed", "2026-12-01", "2026-12-31",
        composition_types=["industry"],
    )
    assert result["saved"] == 1
    assert calls[0][1]["composition_type"] == ["industry"]
    with database.connect() as db:
        row = db.execute(
            """SELECT composition_type, item_name, item_percentage, item_amount
               FROM fund_website_composition"""
        ).fetchone()
        assert row == ("industry", "استخراج ذغال سنگ", 2.25, None)


def test_composition_reports_unknown_profile(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    monkeypatch.setattr(
        sync, "get_json",
        lambda endpoint, params=None: {
            "data": [{
                "date": "2026-12-13", "registration_number": 99999,
                "fund_subunit": None, "portfolio_stock_amount": 10,
            }],
            "meta": {"has_more": False, "next_offset": None},
        },
    )
    result = sync.sync_fund_website_asset_composition(
        "2026-12-01", "2026-12-31"
    )
    assert result["status"] == "partial"
    assert result["saved"] == 0
    assert result["unmatched"] == 1
