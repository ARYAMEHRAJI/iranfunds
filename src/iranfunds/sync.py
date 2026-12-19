"""دریافت محدود اطلاعات پایه و تاریخی Investats و ذخیره آن در SQLite."""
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
        # اگر API برای یک شناسه چند عنوان فرستاد، اولین عنوان را نگه می‌داریم.
        if old and old[0] != name:
            continue
        same_name = db.execute(
            "SELECT category_id FROM fund_categories WHERE name = ?",
            (name,),
        ).fetchone()
        # عنوان تکراری با شناسه دیگر را ذخیره نمی‌کنیم تا کل دریافت متوقف نشود.
        if same_name and same_name[0] != category_id:
            continue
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
    """یک مسیر را با صفحه‌بندی محدود دریافت می‌کند."""
    received = pages = 0
    has_more_any = False
    params_base = {"limit": page_size}

    # فقط دارایی متناظر با صندوق‌های ثبت‌شده را می‌گیریم.
    batches = [None]
    if name == "assets":
        with connect() as db:
            ids = [row[0] for row in db.execute(
                "SELECT investats_id FROM funds ORDER BY investats_id"
            ).fetchall()]
        if not ids:
            return {"endpoint": endpoint, "status": "failed",
                    "error": "ابتدا فهرست صندوق‌ها را دریافت کنید."}
        batches = [ids[i:i + 50] for i in range(0, len(ids), 50)]
        if asset_types:
            params_base["asset_type"] = asset_types

    with connect() as db:
        sync_id = db.execute(
            "INSERT INTO api_sync_log (endpoint, status) VALUES (?, 'running')",
            (endpoint,),
        ).lastrowid

    try:
        for batch in batches:
            offset = 0
            batch_pages = 0
            has_more = False
            while batch_pages < max_pages:
                params = dict(params_base, offset=offset)
                if batch:
                    params["investats_id"] = batch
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
                batch_pages += 1
                has_more = bool(meta.get("has_more"))
                if not has_more:
                    break
                next_offset = meta.get("next_offset")
                if not isinstance(next_offset, int) or next_offset <= offset:
                    raise ValueError(f"Invalid next_offset returned by {endpoint}")
                offset = next_offset
            has_more_any = has_more_any or has_more

        status = "partial" if has_more_any else "success"
        with connect() as db:
            db.execute(
                """UPDATE api_sync_log
                   SET finished_at = CURRENT_TIMESTAMP, status = ?, rows_received = ?
                   WHERE id = ?""",
                (status, received, sync_id),
            )
        return {
            "endpoint": endpoint, "status": status, "rows": received,
            "pages": pages, "has_more": has_more_any,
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
            "endpoint": endpoint, "status": "failed",
            "rows": received, "pages": pages, "error": str(exc),
        }


def sync_reference_data(page_size=100, max_pages=1, asset_types=None):
    """دریافت تعداد محدودی صفحه از دسته‌ها، صندوق‌ها و دارایی‌ها.

    به‌صورت پیش‌فرض از هر مسیر فقط یک صفحه دریافت می‌شود.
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
