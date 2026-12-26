"""آزمون‌های بدون اینترنت برای داده‌های تکمیلی."""
from iranfunds import sync


def add_fund(db_module):
    with db_module.connect() as db:
        db.execute("INSERT INTO funds (investats_id, name) VALUES ('fund:1', 'آزمایشی')")
        db.execute("""INSERT INTO assets (investats_id, asset_type, name)
                      VALUES ('fund:1', 'fund', 'آزمایشی')""")


def test_metadata_is_saved(tmp_path, monkeypatch):
    import iranfunds.database as database
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)

    def fake(endpoint, params=None):
        assert endpoint == "/api/v2/funds/metadata"
        return {"data": [{"investats_id": "fund:1", "custodian": "متولی",
                          "guarantor": "ضامن"}], "meta": {"has_more": False}}

    monkeypatch.setattr(sync, "get_json", fake)
    result = sync.sync_selected_data("metadata")
    assert result["saved"] == 1
    with database.connect() as db:
        row = db.execute("SELECT custodian, guarantor FROM fund_metadata").fetchone()
        assert row == ("متولی", "ضامن")


def test_returns_are_saved_and_updated(tmp_path, monkeypatch):
    import iranfunds.database as database
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)

    def fake(endpoint, params=None):
        assert endpoint == "/api/v2/returns"
        return {"data": [{"investats_id": "fund:1", "date": "2026-12-10",
                          "close": 120, "return_1d": 2.5}],
                "meta": {"has_more": False}}

    monkeypatch.setattr(sync, "get_json", fake)
    result = sync.sync_selected_data("returns", "2026-12-01", "2026-12-31")
    assert result["saved"] == 1
    with database.connect() as db:
        row = db.execute("SELECT close, return_1d FROM asset_returns").fetchone()
        assert row == (120, 2.5)


def test_trading_days_are_saved(tmp_path, monkeypatch):
    import iranfunds.database as database
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()

    def fake(endpoint, params=None):
        assert endpoint == "/api/v2/trading-days"
        return {"data": [{"date": "2026-12-10"}, {"date": "2026-12-11"}],
                "meta": {"has_more": False}}

    monkeypatch.setattr(sync, "get_json", fake)
    result = sync.sync_selected_data("trading_days", "2026-12-01", "2026-12-31")
    assert result["saved"] == 2
    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM trading_days").fetchone()[0] == 2



def test_returns_fetches_all_pages(tmp_path, monkeypatch):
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
    result = sync.sync_selected_data("returns", "2026-12-01", "2026-12-31", max_pages=1)
    assert result["status"] == "success"
    assert calls == [0, 500]
def test_live_returns_skip_assets_missing_from_reference_table(tmp_path, monkeypatch):
    import iranfunds.database as database
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)

    def fake(endpoint, params=None):
        assert endpoint == "/api/v2/returns/live"
        return {"data": [{
            "investats_id": "fund:missing", "updated_at": "2026-12-17T10:00:00Z",
            "close": 100, "return_1d": 1.0,
        }], "meta": {"has_more": False}}

    monkeypatch.setattr(sync, "get_json", fake)
    result = sync.sync_selected_data("returns_live")
    assert result["status"] == "success"
    assert result["saved"] == 0
    assert result["unmatched"] == 1



def test_returns_skip_completed_exact_range(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)
    calls = []

    def fake(endpoint, params=None):
        calls.append(params)
        return {
            "data": [{"investats_id": "fund:1", "date": "2026-12-10",
                      "close": 120, "return_1d": 2.5}],
            "meta": {"has_more": False},
        }

    monkeypatch.setattr(sync, "get_json", fake)
    first = sync.sync_selected_data("returns", "2026-12-01", "2026-12-31")
    second = sync.sync_selected_data("returns", "2026-12-01", "2026-12-31")

    assert first["status"] == "success"
    assert second["status"] == "skipped"
    assert len(calls) == 1
    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM api_sync_coverage").fetchone()[0] == 1



def test_returns_completed_after_following_remaining_pages(tmp_path, monkeypatch):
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
    result = sync.sync_selected_data("returns", "2026-12-01", "2026-12-31", max_pages=1)

    assert result["status"] == "success"
    assert calls == [0, 500]
    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM api_sync_coverage").fetchone()[0] == 1
def test_fund_metadata_refreshes_existing_row(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)
    custodian = {"name": "متولی اول"}
    calls = []

    def fake(endpoint, params=None):
        calls.append(endpoint)
        return {"data": [{
            "investats_id": "fund:1", "custodian": custodian["name"],
            "guarantor": "ضامن",
        }], "meta": {"has_more": False}}

    monkeypatch.setattr(sync, "get_json", fake)
    sync.sync_selected_data("metadata")
    custodian["name"] = "متولی دوم"
    sync.sync_selected_data("metadata")

    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM fund_metadata").fetchone()[0] == 1
        assert db.execute("SELECT custodian FROM fund_metadata").fetchone()[0] == "متولی دوم"
        assert db.execute("SELECT COUNT(*) FROM api_sync_coverage").fetchone()[0] == 0
    assert len(calls) == 2
