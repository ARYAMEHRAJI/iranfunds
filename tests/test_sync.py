from iranfunds import sync


def test_reference_sync_saves_rows_without_raw_payload(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    responses = {
        "/api/v2/funds/categories": {
            "data": [{"category_id": 4, "name": "در سهام", "funds": 2}],
            "meta": {"has_more": False, "next_offset": None},
        },
        "/api/v2/funds": {
            "data": [{
                "investats_id": "fund:100",
                "symbol": "نماد",
                "name": "صندوق آزمایشی",
                "category": "در سهام",
                "category_id": 4,
                "manager": "مدیر",
                "registration_number": 100,
                "aum": 123.0,
            }],
            "meta": {"has_more": False, "next_offset": None},
        },
        "/api/v2/assets": {
            "data": [{
                "investats_id": "fund:100",
                "source": "tse",
                "asset_type": "fund",
                "symbol": "نماد",
                "name": "صندوق آزمایشی",
            }],
            "meta": {"has_more": False, "next_offset": None},
        },
    }

    def fake_get_json(endpoint, params=None):
        if endpoint == "/api/v2/assets":
            assert params["investats_id"] == ["fund:100"]
        return responses[endpoint]

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    result = sync.sync_reference_data(page_size=10, max_pages=1)

    assert [item["status"] for item in result] == ["success"] * 3

    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM fund_categories").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM funds").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM assets").fetchone()[0] == 1
        assert db.execute("SELECT COUNT(*) FROM api_raw_data").fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM api_sync_log WHERE status='success'").fetchone()[0] == 3



def test_reference_sync_fetches_all_pages(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    calls = []

    def fake_get_json(endpoint, params=None):
        calls.append((endpoint, params["offset"]))
        if endpoint == "/api/v2/funds/categories":
            if params["offset"] == 0:
                return {"data": [], "meta": {"has_more": True, "next_offset": 10}}
            return {"data": [], "meta": {"has_more": False, "next_offset": None}}
        if endpoint == "/api/v2/funds":
            return {"data": [{"investats_id": "fund:100", "name": "صندوق"}],
                    "meta": {"has_more": False, "next_offset": None}}
        return {"data": [], "meta": {"has_more": False, "next_offset": None}}

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    result = sync.sync_reference_data(page_size=10, max_pages=1)

    assert result[0]["status"] == "success"
    assert result[0]["pages"] == 2
    assert ("/api/v2/funds/categories", 10) in calls
def test_reference_sync_refreshes_existing_rows(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    version = {"name": "صندوق نسخه اول", "aum": 100}
    category = {"name": "در سهام", "funds": 1}

    def fake_get_json(endpoint, params=None):
        if endpoint == "/api/v2/funds/categories":
            return {"data": [{"category_id": 4, **category}],
                    "meta": {"has_more": False}}
        if endpoint == "/api/v2/funds":
            return {"data": [{
                "investats_id": "fund:100", "symbol": "نماد",
                "name": version["name"], "category": category["name"],
                "category_id": 4, "aum": version["aum"],
            }], "meta": {"has_more": False}}
        return {"data": [{
            "investats_id": "fund:100", "source": "tse",
            "asset_type": "fund", "name": version["name"],
        }], "meta": {"has_more": False}}

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    sync.sync_reference_data(page_size=10)
    version.update(name="صندوق نسخه دوم", aum=200)
    category["funds"] = 2
    sync.sync_reference_data(page_size=10)

    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM funds").fetchone()[0] == 1
        assert db.execute("SELECT name, latest_aum FROM funds").fetchone() == (
            "صندوق نسخه دوم", 200
        )
        assert db.execute("SELECT COUNT(*) FROM assets").fetchone()[0] == 1
        assert db.execute("SELECT name FROM assets").fetchone()[0] == "صندوق نسخه دوم"
        assert db.execute("SELECT fund_count FROM fund_categories").fetchone()[0] == 2


def test_reference_sync_keeps_first_name_for_duplicate_category_id(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")

    def fake_get_json(endpoint, params=None):
        if endpoint == "/api/v2/funds/categories":
            return {"data": [
                {"category_id": 5, "name": "طلا", "funds": 10},
                {"category_id": 5, "name": "در اوراق بهادار مبتنی بر سپرده کالایی", "funds": 10},
            ], "meta": {"has_more": False}}
        if endpoint == "/api/v2/funds":
            return {"data": [{"investats_id": "fund:100", "name": "صندوق"}],
                    "meta": {"has_more": False}}
        return {"data": [{"investats_id": "fund:100", "name": "صندوق"}],
                "meta": {"has_more": False}}

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    result = sync.sync_reference_data(page_size=10, max_pages=1)

    assert [item["status"] for item in result] == ["success"] * 3
    with database.connect() as db:
        assert db.execute("SELECT category_id, name FROM fund_categories").fetchone() == (5, "طلا")
        assert db.execute("SELECT COUNT(*) FROM fund_category_names").fetchone()[0] == 2
        assert db.execute("SELECT COUNT(*) FROM api_raw_data").fetchone()[0] == 0


def test_fund_history_uses_start_and_end_date_filters(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    captured = {}

    def fake_get_json(endpoint, params=None):
        captured["endpoint"] = endpoint
        captured["params"] = params
        return {"data": [], "meta": {"has_more": False}}

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    with database.connect() as db:
        db.execute("INSERT INTO funds (investats_id, name) VALUES ('fund:100', 'صندوق')")
    result = sync.sync_fund_history(
        "aum", "2026-12-01", "2026-12-15", page_size=10, max_pages=1
    )

    assert result["status"] == "success"
    assert captured["endpoint"] == "/api/v2/funds/aum"
    assert captured["params"]["start_date"] == "2026-12-01"
    assert captured["params"]["end_date"] == "2026-12-15"


def test_live_price_bubble_keeps_only_latest_row(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()

    with database.connect() as db:
        db.execute(
            """INSERT INTO funds (investats_id, name)
               VALUES ('fund:100', 'صندوق آزمایشی')"""
        )
        db.execute(
            """INSERT INTO assets (investats_id, name)
               VALUES ('fund:100', 'صندوق آزمایشی')"""
        )
        fund_id = db.execute("SELECT id FROM funds").fetchone()[0]
        db.execute(
            """INSERT INTO fund_price_bubbles (fund_id, bubble_date, bubble_pct)
               VALUES (?, '2026-12-18', 1.5)""",
            (fund_id,),
        )

    def fake_get_json(endpoint, params=None):
        assert endpoint == "/api/v2/funds/price-bubble/live"
        assert params["investats_id"] == ["fund:100"]
        return {
            "data": [{
                "investats_id": "fund:100",
                "symbol": "نماد",
                "date": "2026-12-19",
                "bubble": -0.2,
            }],
            "meta": {"has_more": False},
        }

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    result = sync.sync_market_data("price_bubble_live", page_size=10, max_pages=1)

    assert result["status"] == "success"
    with database.connect() as db:
        rows = db.execute(
            "SELECT bubble_date, bubble_pct FROM fund_price_bubbles WHERE fund_id=?",
            (fund_id,),
        ).fetchall()
        assert rows == [("2026-12-19", -0.2)]


def test_aum_sync_keeps_only_latest_row_per_fund(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()

    with database.connect() as db:
        db.execute(
            "INSERT INTO funds (investats_id, name) VALUES ('fund:100', 'صندوق آزمایشی')"
        )

    def fake_get_json(endpoint, params=None):
        assert endpoint == "/api/v2/funds/aum"
        return {
            "data": [
                {"investats_id": "fund:100", "date": "2026-12-10", "aum": 100},
                {"investats_id": "fund:100", "date": "2026-12-15", "aum": 150},
            ],
            "meta": {"has_more": False},
        }

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    result = sync.sync_fund_history(
        "aum", "2026-12-01", "2026-12-19", page_size=10, max_pages=1
    )

    assert result["status"] == "success"
    with database.connect() as db:
        rows = db.execute(
            "SELECT report_date, aum FROM fund_aum"
        ).fetchall()
        assert rows == [("2026-12-15", 150)]


def test_portfolio_uses_start_and_end_date_filters(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()

    with database.connect() as db:
        db.execute(
            "INSERT INTO funds (investats_id, name) VALUES ('fund:100', 'صندوق آزمایشی')"
        )

    captured = {}

    def fake_get_json(endpoint, params=None):
        captured["endpoint"] = endpoint
        captured["params"] = params
        return {
            "data": [{
                "investats_id": "fund:100",
                "date": "2026-12-15",
                "holding": "سپرده بانکی",
                "weight": 12.5,
            }],
            "meta": {"has_more": False},
        }

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    result = sync.sync_fund_portfolio_data(
        "portfolio", "2026-12-01", "2026-12-19", page_size=10, max_pages=1
    )

    assert result["status"] == "success"
    assert captured["endpoint"] == "/api/v2/funds/portfolio"
    assert captured["params"]["start_date"] == "2026-12-01"
    assert captured["params"]["end_date"] == "2026-12-19"
