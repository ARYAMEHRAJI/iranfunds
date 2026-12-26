"""آزمون‌های بدون اینترنت برای ریسک و تخصیص دارایی صندوق‌ها."""
from iranfunds import sync
import pytest


def add_fund(database):
    with database.connect() as db:
        db.execute(
            "INSERT INTO funds (investats_id, name) VALUES (?, ?)",
            ("fund:1", "صندوق آزمایشی"),
        )


def test_fund_risk_and_allocation_are_saved(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)

    def fake_get_json(endpoint, params=None):
        row = {"date": "2026-12-08", "investats_id": "fund:1"}
        if endpoint.endswith("/alpha-beta"):
            row.update({"alpha_pct": 12.5, "beta": 1.2})
        elif endpoint.endswith("/sector-beta"):
            row.update({
                "alpha_pct": 8.5, "beta": 0.9,
                "industry": "فلزات اساسی", "industry_id": metal_id,
            })
        else:
            row.update({
                "stock_pct": 60, "bond_pct": 10, "deposit_pct": 20,
                "cash_pct": 5, "other_pct": 5, "top5_pct": 30,
            })
        return {"data": [row], "meta": {"has_more": False, "next_offset": None}}

    metal_id = 20
    monkeypatch.setattr(sync, "get_json", fake_get_json)
    alpha = sync.sync_fund_metrics("alpha_beta", "2026-12-01", "2026-12-31")
    sector = sync.sync_fund_metrics("sector_beta", "2026-12-01", "2026-12-31")
    allocation = sync.sync_fund_metrics(
        "asset_allocation", "2026-12-01", "2026-12-31"
    )

    assert alpha["saved"] == sector["saved"] == allocation["saved"] == 1
    with database.connect() as db:
        risk = db.execute(
            """SELECT benchmark_type, alpha_pct, beta, industry_id, industry_name
               FROM fund_risk_metrics ORDER BY benchmark_type"""
        ).fetchall()
        assert risk == [
            ("industry", 8.5, 0.9, 20, "فلزات اساسی"),
            ("market", 12.5, 1.2, None, None),
        ]
        allocation_row = db.execute(
            """SELECT stock_pct, bond_pct, deposit_pct, cash_pct,
                      other_pct, top5_pct FROM fund_asset_allocations"""
        ).fetchone()
        assert allocation_row == (60, 10, 20, 5, 5, 30)
        assert db.execute("SELECT COUNT(*) FROM api_raw_data").fetchone()[0] == 3


def test_fund_metrics_reports_unknown_fund(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)
    monkeypatch.setattr(
        sync, "get_json",
        lambda endpoint, params=None: {
            "data": [{
                "date": "2026-12-08", "investats_id": "fund:missing",
                "alpha_pct": 1, "beta": 1,
            }],
            "meta": {"has_more": False, "next_offset": None},
        },
    )
    result = sync.sync_fund_metrics(
        "alpha_beta", "2026-12-01", "2026-12-31"
    )
    assert result["status"] == "success"
    assert result["saved"] == 0
    assert result["ignored"] == 1
    assert result["unmatched"] == 0



@pytest.mark.parametrize("kind", ["alpha_beta", "sector_beta", "asset_allocation"])
def test_completed_fund_metrics_range_is_not_requested_twice(
    tmp_path, monkeypatch, kind
):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)
    calls = []

    def fake_get_json(endpoint, params=None):
        calls.append(endpoint)
        row = {"date": "2026-12-08", "investats_id": "fund:1"}
        if kind == "asset_allocation":
            row.update({"stock_pct": 60, "bond_pct": 10})
        else:
            row.update({"alpha_pct": 10, "beta": 1.1})
        return {"data": [row], "meta": {"has_more": False}}

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    first = sync.sync_fund_metrics(kind, "2026-12-01", "2026-12-31")
    second = sync.sync_fund_metrics(kind, "2026-12-01", "2026-12-31")

    assert first["status"] == "success"
    assert second["status"] == "skipped"
    assert len(calls) == 1
    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM api_sync_coverage").fetchone()[0] == 1


@pytest.mark.parametrize("kind", ["alpha_beta", "sector_beta", "asset_allocation"])

@pytest.mark.parametrize("kind", ["alpha_beta", "sector_beta", "asset_allocation"])
def test_fund_metrics_range_follows_all_pages_and_marks_complete(
    tmp_path, monkeypatch, kind
):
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
    first = sync.sync_fund_metrics(kind, "2026-12-01", "2026-12-31", max_pages=1)
    second = sync.sync_fund_metrics(kind, "2026-12-01", "2026-12-31", max_pages=1)

    assert first["status"] == "success"
    assert second["status"] == "skipped"
    assert calls == [0, 100]
    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM api_sync_coverage").fetchone()[0] == 1
def test_unmatched_fund_metrics_range_is_not_marked_complete(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)
    calls = []

    def fake_get_json(endpoint, params=None):
        calls.append(endpoint)
        return {"data": [{
            "date": "2026-12-08", "investats_id": "fund:unknown",
            "alpha_pct": 1, "beta": 1,
        }], "meta": {"has_more": False}}

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    first = sync.sync_fund_metrics(
        "alpha_beta", "2026-12-01", "2026-12-31"
    )
    second = sync.sync_fund_metrics(
        "alpha_beta", "2026-12-01", "2026-12-31"
    )

    assert first["status"] == "success"
    assert second["status"] == "skipped"
    assert len(calls) == 1
    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM api_sync_coverage").fetchone()[0] == 1

def test_asset_allocation_requests_only_known_fund_ids(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)
    calls = []

    def fake_get_json(endpoint, params=None):
        calls.append(params)
        return {
            "data": [{
                "date": "2026-12-08", "investats_id": "fund:1",
                "stock_pct": 60, "bond_pct": 20,
            }],
            "meta": {"has_more": False, "next_offset": None},
        }

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    result = sync.sync_fund_metrics("asset_allocation", page_size=5000, max_pages=1)

    assert result["status"] == "success"
    assert result["saved"] == 1
    assert len(calls) == 1
    assert calls[0]["investats_id"] == ["fund:1"]



def test_asset_allocation_ignores_unrequested_rows(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)

    def fake_get_json(endpoint, params=None):
        return {
            "data": [
                {"date": "2026-12-08", "investats_id": "fund:1",
                 "stock_pct": 60, "bond_pct": 20},
                {"date": "2026-12-08", "investats_id": "fund:not-requested",
                 "stock_pct": 30, "bond_pct": 30},
            ],
            "meta": {"has_more": False, "next_offset": None},
        }

    monkeypatch.setattr(sync, "get_json", fake_get_json)
    result = sync.sync_fund_metrics("asset_allocation", page_size=5000, max_pages=1)

    assert result["status"] == "success"
    assert result["saved"] == 1
    with database.connect() as db:
        assert db.execute("SELECT COUNT(*) FROM fund_asset_allocations").fetchone()[0] == 1


def test_asset_allocation_known_fund_without_date_is_ignored(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)

    monkeypatch.setattr(
        sync, "get_json",
        lambda endpoint, params=None: {
            "data": [{"investats_id": "fund:1", "stock_pct": 60}],
            "meta": {"has_more": False, "next_offset": None},
        },
    )
    result = sync.sync_fund_metrics("asset_allocation", page_size=5000, max_pages=1)

    assert result["status"] == "success"
    assert result["saved"] == 0
    assert result["ignored"] == 1
    assert result["unmatched"] == 0


def test_asset_allocation_ignores_funds_with_no_matching_record(
    tmp_path, monkeypatch
):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.initialize()
    add_fund(database)

    monkeypatch.setattr(
        sync, "get_json",
        lambda endpoint, params=None: {
            "data": [{
                "date": "2026-12-08", "investats_id": "fund:outside",
                "stock_pct": 40,
            }],
            "meta": {"has_more": False, "next_offset": None},
        },
    )
    result = sync.sync_fund_metrics("asset_allocation", page_size=5000, max_pages=1)

    assert result["status"] == "success"
    assert result["saved"] == 0
    assert result["ignored"] == 1
    assert result["unmatched"] == 0
