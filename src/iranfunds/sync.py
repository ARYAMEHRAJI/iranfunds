"""Bounded synchronization of Investats reference data into SQLite."""
import json

from .api import get_json
from .database import connect, initialize

ENDPOINTS = {
    "categories": "/api/v2/funds/categories",
    "funds": "/api/v2/funds",
    "assets": "/api/v2/assets",
}


def _save_raw(db, endpoint, params, payload):
    db.execute(
        """INSERT INTO api_raw_data (endpoint, query_params, payload)
           VALUES (?, ?, ?)""",
        (
            endpoint,
            json.dumps(params, ensure_ascii=False, sort_keys=True),
            json.dumps(payload, ensure_ascii=False),
        ),
    )


def _save_categories(db, rows):
    for row in rows:
        category_id = row.get("category_id")
        name = row.get("name")
        if category_id is None or not name:
            continue
        old = db.execute(
            "SELECT name FROM fund_categories WHERE category_id = ?",
            (category_id,),
        ).fetchone()
        if old and old[0] != name:
            raise ValueError(
                f"Investats returned conflicting names for category_id={category_id}: "
                f"{old[0]!r} and {name!r}"
            )
        same_name = db.execute(
            "SELECT category_id FROM fund_categories WHERE name = ?",
            (name,),
        ).fetchone()
        if same_name and same_name[0] != category_id:
            raise ValueError(
                f"Investats returned category name {name!r} with multiple IDs"
            )
        db.execute(
            """INSERT INTO fund_categories (category_id, name, fund_count)
               VALUES (?, ?, ?)
               ON CONFLICT(category_id) DO UPDATE SET
                   name = excluded.name,
                   fund_count = excluded.fund_count""",
            (category_id, name, row.get("funds")),
        )


def _save_funds(db, rows):
    for row in rows:
        investats_id = row.get("investats_id")
        if not investats_id:
            continue
        category_id = row.get("category_id")
        if category_id is not None:
            exists = db.execute(
                "SELECT 1 FROM fund_categories WHERE category_id = ?",
                (category_id,),
            ).fetchone()
            if not exists:
                category_id = None
        name = row.get("name") or row.get("symbol") or investats_id
        db.execute(
            """INSERT INTO funds (
                   investats_id, symbol, name, category_id, category_name,
                   manager, registration_number, latest_aum, last_seen_at
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
               ON CONFLICT(investats_id) DO UPDATE SET
                   symbol = excluded.symbol,
                   name = excluded.name,
                   category_id = excluded.category_id,
                   category_name = excluded.category_name,
                   manager = excluded.manager,
                   registration_number = excluded.registration_number,
                   latest_aum = excluded.latest_aum,
                   last_seen_at = CURRENT_TIMESTAMP""",
            (
                investats_id, row.get("symbol"), name, category_id,
                row.get("category"), row.get("manager"),
                row.get("registration_number"), row.get("aum"),
            ),
        )


def _save_assets(db, rows):
    for row in rows:
        investats_id = row.get("investats_id")
        if not investats_id:
            continue
        name = row.get("name") or row.get("symbol") or investats_id
        db.execute(
            """INSERT INTO assets (
                   investats_id, source, asset_type, symbol, name, last_seen_at
               ) VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
               ON CONFLICT(investats_id) DO UPDATE SET
                   source = excluded.source,
                   asset_type = excluded.asset_type,
                   symbol = excluded.symbol,
                   name = excluded.name,
                   last_seen_at = CURRENT_TIMESTAMP""",
            (
                investats_id, row.get("source"), row.get("asset_type"),
                row.get("symbol"), name,
            ),
        )


def _sync_endpoint(name, endpoint, page_size, max_pages, asset_types=None):
    received = 0
    pages = 0
    has_more = False
    params_base = {"limit": page_size}
    if name == "assets" and asset_types:
        params_base["asset_type"] = asset_types

    with connect() as db:
        cursor = db.execute(
            "INSERT INTO api_sync_log (endpoint, status) VALUES (?, 'running')",
            (endpoint,),
        )
        sync_id = cursor.lastrowid

    try:
        offset = 0
        while pages < max_pages:
            params = dict(params_base, offset=offset)
            payload = get_json(endpoint, params=params)
            if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                raise ValueError(f"Unexpected response shape from {endpoint}: expected data[]")
            rows = payload["data"]
            meta = payload.get("meta") or {}
            with connect() as db:
                _save_raw(db, endpoint, params, payload)
                if name == "categories":
                    _save_categories(db, rows)
                elif name == "funds":
                    _save_funds(db, rows)
                elif name == "assets":
                    _save_assets(db, rows)
            received += len(rows)
            pages += 1
            has_more = bool(meta.get("has_more"))
            if not has_more:
                break
            next_offset = meta.get("next_offset")
            if not isinstance(next_offset, int) or next_offset <= offset:
                raise ValueError(f"Invalid next_offset returned by {endpoint}")
            offset = next_offset

        status = "partial" if has_more else "success"
        with connect() as db:
            db.execute(
                """UPDATE api_sync_log
                   SET finished_at = CURRENT_TIMESTAMP, status = ?, rows_received = ?
                   WHERE id = ?""",
                (status, received, sync_id),
            )
        return {
            "endpoint": endpoint,
            "status": status,
            "rows": received,
            "pages": pages,
            "has_more": has_more,
        }
    except Exception as exc:
        with connect() as db:
            db.execute(
                """UPDATE api_sync_log
                   SET finished_at = CURRENT_TIMESTAMP, status = 'failed',
                       rows_received = ?, error_message = ?
                   WHERE id = ?""",
                (received, str(exc)[:1000], sync_id),
            )
        return {
            "endpoint": endpoint,
            "status": "failed",
            "rows": received,
            "pages": pages,
            "error": str(exc),
        }


def sync_reference_data(page_size=100, max_pages=1, asset_types=None):
    """Sync one or more bounded pages of categories, funds and assets.

    Defaults to one page per endpoint. Set asset_types to a list such as
    ["fund", "stock"] to narrow the asset directory request.
    """
    if not 1 <= page_size <= 5000:
        raise ValueError("page_size must be between 1 and 5000")
    if not 1 <= max_pages <= 100:
        raise ValueError("max_pages must be between 1 and 100")

    initialize()
    results = []
    for name in ("categories", "funds", "assets"):
        results.append(
            _sync_endpoint(
                name, ENDPOINTS[name], page_size, max_pages, asset_types
            )
        )
    return results


# دریافت تاریخچه AUM و بازدهی صندوق‌ها با بازه و تعداد صفحه محدود
def sync_fund_history(kind, start_date, end_date, page_size=100, max_pages=1):
    """تاریخچه AUM یا بازدهی را برای صندوق‌های شناخته‌شده ذخیره می‌کند."""
    from datetime import date

    # تاریخ‌ها باید به شکل سال-ماه-روز باشند.
    date.fromisoformat(start_date)
    date.fromisoformat(end_date)
    if start_date > end_date:
        raise ValueError("تاریخ شروع نباید بعد از تاریخ پایان باشد.")
    if kind not in ("aum", "returns"):
        raise ValueError("نوع داده فقط aum یا returns است.")
    if not 1 <= page_size <= 5000 or not 1 <= max_pages <= 100:
        raise ValueError("اندازه صفحه یا تعداد صفحات نامعتبر است.")

    endpoint = f"/api/v2/funds/{kind}"
    table = "fund_aum" if kind == "aum" else "fund_returns"
    date_column = "report_date" if kind == "aum" else "return_date"
    fields = (
        "redemption_nav, units, aum, aum_usd, nav_return, net_fund_flow"
        if kind == "aum" else
        "return_1d, return_7d, return_30d, return_90d, return_180d, "
        "return_365d, return_since_inception"
    )

    initialize()
    with connect() as db:
        sync_id = db.execute(
            "INSERT INTO api_sync_log (endpoint, status) VALUES (?, 'running')",
            (endpoint,),
        ).lastrowid

    received = saved = unmatched = pages = 0
    has_more = False
    try:
        offset = 0
        while pages < max_pages:
            # بازه تاریخی اجباری است تا از دریافت ناخواسته کل تاریخچه جلوگیری شود.
            params = {
                "start_date": start_date, "end_date": end_date,
                "limit": page_size, "offset": offset,
            }
            payload = get_json(endpoint, params=params)
            if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                raise ValueError(f"ساختار پاسخ {endpoint} معتبر نیست.")

            rows = payload["data"]
            with connect() as db:
                _save_raw(db, endpoint, params, payload)
                for row in rows:
                    fund = db.execute(
                        "SELECT id FROM funds WHERE investats_id = ?",
                        (row.get("investats_id"),),
                    ).fetchone()
                    day = row.get("date")
                    if not fund or not day:
                        unmatched += 1
                        continue
                    values = [fund[0], day] + [row.get(x.strip()) for x in fields.split(",")]
                    marks = ", ".join("?" for _ in values)
                    updates = ", ".join(
                        f"{column.strip()}=excluded.{column.strip()}"
                        for column in fields.split(",")
                    )
                    db.execute(
                        f"INSERT INTO {table} (fund_id, {date_column}, {fields}) "
                        f"VALUES ({marks}) ON CONFLICT(fund_id, {date_column}) "
                        f"DO UPDATE SET {updates}",
                        values,
                    )
                    saved += 1

            received += len(rows)
            pages += 1
            meta = payload.get("meta") or {}
            has_more = bool(meta.get("has_more"))
            if not has_more:
                break
            next_offset = meta.get("next_offset")
            if not isinstance(next_offset, int) or next_offset <= offset:
                raise ValueError("مقدار next_offset در پاسخ معتبر نیست.")
            offset = next_offset

        status = "partial" if has_more or unmatched else "success"
        with connect() as db:
            db.execute(
                """UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP,
                   status=?, rows_received=? WHERE id=?""",
                (status, received, sync_id),
            )
        return {
            "endpoint": endpoint, "status": status, "rows": received,
            "saved": saved, "unmatched": unmatched, "pages": pages,
        }
    except Exception as exc:
        with connect() as db:
            db.execute(
                """UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP,
                   status='failed', rows_received=?, error_message=? WHERE id=?""",
                (received, str(exc)[:1000], sync_id),
            )
        return {"endpoint": endpoint, "status": "failed", "error": str(exc)}
