"""آزمون‌های بدون اینترنت برای جریان پول و ترکیب سرمایه‌گذاران."""
from iranfunds import sync


def add_fund(database):
    with database.connect() as db:
        db.execute(
            "INSERT INTO funds (investats_id, name) VALUES (?, ?)",
            ("fund:1", "صندوق آزمایشی"),
        )
        db.execute(
            """INSERT INTO assets (investats_id, source, asset_type, name)
               VALUES (?, ?, ?, ?)""",
            ("fund:1", "investats", "fund", "صندوق آزمایشی"),
        )


def test_cash_flow_is_saved_and_updated(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)
    value = {"flow": 12.5}

    def fake_get_json(endpoint, params=None):
        assert endpoint == "/api/v2/cash-flow/assets"
        assert params["investats_id"] == ["fund:1"]
        return {
            "data": [{
                "date": "2026-12-08", "investats_id": "fund:1",
                "buy_per_capita": 100, "sell_per_capita": -80,
                "individual_cash_flow": value["flow"],
                "individual_buy_value": 500, "individual_sell_value": 487.5,
            }],
            "meta": {"has_more": False},
        }

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    first = sync.sync_fund_flow_data("cash_flow", "2026-12-01", "2026-12-31")
    value["flow"] = 20
    second = sync.sync_fund_flow_data("cash_flow", "2026-12-01", "2026-12-31")

    assert first["saved"] == second["saved"] == 1
    with database.connect() as db:
        row = db.execute(
            """SELECT buy_per_capita, individual_cash_flow
               FROM asset_cash_flows WHERE asset_id='fund:1'"""
        ).fetchone()
        assert row == (100, 20)
        assert db.execute("SELECT COUNT(*) FROM asset_cash_flows").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM api_raw_data").fetchone()[0] == 2


def test_investor_mix_and_unknown_fund(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)

    def fake_get_json(endpoint, params=None):
        assert endpoint == "/api/v2/funds/investor-mix"
        return {
            "data": [
                {
                    "date": "2026-12-08", "investats_id": "fund:1",
                    "institutional_pct": 65, "individual_pct": 35,
                },
                {
                    "date": "2026-12-08", "investats_id": "fund:missing",
                    "institutional_pct": 50, "individual_pct": 50,
                },
            ],
            "meta": {"has_more": False},
        }

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    result = sync.sync_fund_flow_data(
        "investor_mix", "2026-12-01", "2026-12-31"
    )

    assert result["status"] == "partial"
    assert result["saved"] == 1
    assert result["unmatched"] == 1
    with database.connect() as db:
        row = db.execute(
            "SELECT institutional_pct, individual_pct FROM fund_investor_mix"
        ).fetchone()
        assert row == (65, 35)


def test_flow_sync_requires_existing_asset_mapping(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)
    with database.connect() as db:
        db.execute("DELETE FROM assets WHERE investats_id='fund:1'")

    def unexpected_call(*args, **kwargs):
        raise AssertionError("در نبود نگاشت نباید API فراخوانی شود.")

    monkeypatch.setattr(sync, "get_json", unexpected_call)
    result = sync.sync_fund_flow_data(
        "cash_flow", "2026-12-01", "2026-12-31"
    )
    assert result["status"] == "failed"
