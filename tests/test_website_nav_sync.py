"""آزمون‌های بدون اینترنت برای فهرست پروفایل‌ها و NAV وب‌سایت صندوق‌ها."""
from iranfunds import sync


def test_website_profiles_and_nav_are_saved(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    with database.connect() as db:
        db.execute(
            "INSERT INTO funds (investats_id, name, registration_number) VALUES (?, ?, ?)",
            ("fund:1", "صندوق آزمایشی", 12147),
        )

    def fake_get_json(endpoint, params=None):
        if endpoint.endswith("/funds"):
            rows = [{
                "registration_number": 12147, "fund_subunit": "fund:1",
                "fund_name": "صندوق آزمایشی", "ins_code": "123",
                "first_date": "2023-01-01", "last_date": "2026-12-13",
                "days": 1000, "composition_days": 900,
            }]
        else:
            rows = [{
                "date": "2026-12-13", "registration_number": 12147,
                "fund_subunit": "fund:1", "issuance_nav": 40117,
                "redemption_nav": 39696, "net_asset": 1000000,
                "units_total": 250, "investor_count": 20,
            }]
        return {"data": rows, "meta": {"has_more": False, "next_offset": None}}

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    profiles = sync.sync_fund_website_profiles()
    nav = sync.sync_fund_website_nav("2026-12-01", "2026-12-31")

    assert profiles["saved"] == 1
    assert nav["saved"] == 1
    with database.connect() as db:
        profile = db.execute(
            "SELECT fund_id FROM fund_website_profiles WHERE registration_number=12147"
        ).fetchone()
        assert profile[0] is None
        row = db.execute(
            "SELECT issuance_nav, redemption_nav FROM fund_nav"
        ).fetchone()
        assert row == (40117, 39696)
        assert db.execute("SELECT COUNT(*) FROM api_raw_data").fetchone()[0] == 2


def test_website_nav_reports_unknown_profile(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    monkeypatch.setattr(
        sync, "get_json",
        lambda endpoint, params=None: {
            "data": [{
                "date": "2026-12-13", "registration_number": 99999,
                "fund_subunit": None, "redemption_nav": 100,
            }],
            "meta": {"has_more": False, "next_offset": None},
        },
    )

    result = sync.sync_fund_website_nav("2026-12-01", "2026-12-31")
    assert result["status"] == "success"
    assert result["saved"] == 0
    assert result["ignored"] == 1
    assert result["unmatched"] == 0



def test_completed_nav_range_is_not_requested_twice(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    with database.connect() as db:
        db.execute(
            """INSERT INTO fund_website_profiles
               (registration_number, fund_subunit) VALUES (12147, 'fund:1')"""
        )

    calls = []

    def fake_get_json(endpoint, params=None):
        calls.append(params)
        return {"data": [{
            "date": "2026-12-13", "registration_number": 12147,
            "fund_subunit": "fund:1", "issuance_nav": 100,
        }], "meta": {"has_more": False}}

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    first = sync.sync_fund_website_nav("2026-12-01", "2026-12-31")
    second = sync.sync_fund_website_nav("2026-12-01", "2026-12-31")

    assert first["status"] == "success"
    assert second["status"] == "skipped"
    assert len(calls) == 1



def test_nav_range_follows_all_pages_and_marks_complete(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    calls = []

    def fake_get_json(endpoint, params=None):
        calls.append(params["offset"])
        row = {
            "date": "2026-12-13", "registration_number": 99999,
            "fund_subunit": None, "redemption_nav": 100,
        }
        if params["offset"] == 0:
            return {"data": [row], "meta": {"has_more": True, "next_offset": 100}}
        return {"data": [row], "meta": {"has_more": False, "next_offset": None}}

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    first = sync.sync_fund_website_nav("2026-12-01", "2026-12-31", max_pages=1)
    second = sync.sync_fund_website_nav("2026-12-01", "2026-12-31")

    assert first["status"] == "success"
    assert second["status"] == "skipped"
    assert calls == [0, 100]
