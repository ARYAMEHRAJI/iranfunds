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


# دریافت فهرست صندوق‌های دارای اطلاعات وب‌سایتی
def sync_fund_website_profiles(page_size=100, max_pages=1):
    """فهرست پوشش وب‌سایت صندوق‌ها را ذخیره می‌کند."""
    if not 1 <= page_size <= 5000 or not 1 <= max_pages <= 100:
        raise ValueError("اندازه صفحه یا تعداد صفحات نامعتبر است.")

    endpoint = "/api/v2/fund-websites/funds"
    initialize()
    with connect() as db:
        sync_id = db.execute(
            "INSERT INTO api_sync_log (endpoint, status) VALUES (?, 'running')",
            (endpoint,),
        ).lastrowid

    received = saved = pages = 0
    has_more = False
    try:
        offset = 0
        while pages < max_pages:
            params = {"limit": page_size, "offset": offset}
            payload = get_json(endpoint, params=params)
            if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                raise ValueError("ساختار پاسخ فهرست صندوق‌های وب‌سایتی معتبر نیست.")

            rows = payload["data"]
            with connect() as db:
                _save_raw(db, endpoint, params, payload)
                for row in rows:
                    registration_number = row.get("registration_number")
                    if registration_number is None:
                        continue
                    subunit = row.get("fund_subunit") or "none"
                    # نگاشت به جدول صندوق‌ها تا تأیید شناسه‌ها انجام نمی‌شود.
                    fund_id = None
                    db.execute(
                        """INSERT INTO fund_website_profiles (
                               registration_number, fund_subunit, fund_name, ins_code,
                               source_site, scraper_type, first_date, last_date,
                               days, composition_days, fund_id
                           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                           ON CONFLICT(registration_number, fund_subunit) DO UPDATE SET
                               fund_name=excluded.fund_name,
                               ins_code=excluded.ins_code,
                               source_site=excluded.source_site,
                               scraper_type=excluded.scraper_type,
                               first_date=excluded.first_date,
                               last_date=excluded.last_date,
                               days=excluded.days,
                               composition_days=excluded.composition_days,
                               fund_id=excluded.fund_id""",
                        (
                            registration_number, subunit, row.get("fund_name"),
                            row.get("ins_code"), row.get("source_site"),
                            row.get("scraper_type"), row.get("first_date"),
                            row.get("last_date"), row.get("days"),
                            row.get("composition_days"), fund_id,
                        ),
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

        status = "partial" if has_more else "success"
        with connect() as db:
            db.execute(
                """UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP,
                   status=?, rows_received=? WHERE id=?""",
                (status, received, sync_id),
            )
        return {
            "endpoint": endpoint, "status": status, "rows": received,
            "saved": saved, "pages": pages,
        }
    except Exception as exc:
        with connect() as db:
            db.execute(
                """UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP,
                   status='failed', rows_received=?, error_message=? WHERE id=?""",
                (received, str(exc)[:1000], sync_id),
            )
        return {"endpoint": endpoint, "status": "failed", "error": str(exc)}


# دریافت NAV روزانه برای پروفایل‌های شناسایی‌شده
def sync_fund_website_nav(start_date, end_date, page_size=100, max_pages=1):
    """تاریخچه NAV وب‌سایت صندوق‌ها را در بازه محدود ذخیره می‌کند."""
    from datetime import date

    date.fromisoformat(start_date)
    date.fromisoformat(end_date)
    if start_date > end_date:
        raise ValueError("تاریخ شروع نباید بعد از تاریخ پایان باشد.")
    if not 1 <= page_size <= 5000 or not 1 <= max_pages <= 100:
        raise ValueError("اندازه صفحه یا تعداد صفحات نامعتبر است.")

    endpoint = "/api/v2/fund-websites/nav"
    columns = (
        "issuance_nav, redemption_nav, statistical_nav, ordinary_unit_nav, "
        "super_issuance_nav, super_redemption_nav, super_statistical_nav, "
        "net_asset, net_asset_ordinary, net_asset_super, units_total, "
        "units_ordinary, units_super, units_subscribed_day, units_redeemed_day, "
        "units_subscribed_ordinary_day, units_redeemed_ordinary_day, "
        "units_subscribed_super_day, units_redeemed_super_day, investor_count, "
        "leverage_ratio, annualized_return_ordinary, annualized_return_super, "
        "annualized_return_fund"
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
            params = {
                "start_date": start_date, "end_date": end_date,
                "limit": page_size, "offset": offset,
            }
            payload = get_json(endpoint, params=params)
            if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                raise ValueError("ساختار پاسخ NAV وب‌سایت صندوق‌ها معتبر نیست.")

            rows = payload["data"]
            with connect() as db:
                _save_raw(db, endpoint, params, payload)
                for row in rows:
                    registration_number = row.get("registration_number")
                    nav_date = row.get("date")
                    if registration_number is None or not nav_date:
                        unmatched += 1
                        continue
                    subunit = row.get("fund_subunit") or "none"
                    profile = db.execute(
                        """SELECT id FROM fund_website_profiles
                           WHERE registration_number=? AND fund_subunit=?""",
                        (registration_number, subunit),
                    ).fetchone()
                    if not profile:
                        unmatched += 1
                        continue

                    values = [profile[0], nav_date] + [
                        row.get(column.strip()) for column in columns.split(",")
                    ]
                    marks = ", ".join("?" for _ in values)
                    updates = ", ".join(
                        f"{column.strip()}=excluded.{column.strip()}"
                        for column in columns.split(",")
                    )
                    db.execute(
                        f"INSERT INTO fund_nav (profile_id, nav_date, {columns}) "
                        f"VALUES ({marks}) ON CONFLICT(profile_id, nav_date) "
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


# دریافت ترکیب کلی و جزئی دارایی‌های صندوق‌ها
def sync_fund_website_composition(
    kind, start_date, end_date, page_size=100, max_pages=1,
    composition_types=None,
):
    """ترکیب دارایی یا صنایع صندوق‌ها را در بازه محدود ذخیره می‌کند."""
    from datetime import date

    date.fromisoformat(start_date)
    date.fromisoformat(end_date)
    if start_date > end_date:
        raise ValueError("تاریخ شروع نباید بعد از تاریخ پایان باشد.")
    if kind not in ("asset", "detailed"):
        raise ValueError("نوع داده باید asset یا detailed باشد.")
    if not 1 <= page_size <= 5000 or not 1 <= max_pages <= 100:
        raise ValueError("اندازه صفحه یا تعداد صفحات نامعتبر است.")
    if composition_types and any(x not in ("asset", "industry") for x in composition_types):
        raise ValueError("نوع ترکیب فقط asset یا industry است.")

    endpoint = (
        "/api/v2/fund-websites/asset-composition"
        if kind == "asset" else "/api/v2/fund-websites/composition"
    )
    asset_fields = {
        "portfolio_top_five_amount": "portfolio_top_five_amount",
        "portfolio_top_five_percentage": "portfolio_top_five_percentage",
        "portfolio_other_stock_amount": "portfolio_other_stock_amount",
        "portfolio_other_stock_percentage": "portfolio_other_stock_percentage",
        "portfolio_stock_amount": "portfolio_stock_amount",
        "portfolio_stock_percentage": "portfolio_stock_percentage",
        "portfolio_commodity_amount": "portfolio_commodity_amount",
        "portfolio_commodity_percentage": "portfolio_commodity_percentage",
        "portfolio_bond_amount": "portfolio_bond_amount",
        "portfolio_bond_percentage": "portfolio_bond_percentage",
        "portfolio_deposit_amount": "portfolio_deposit_amount",
        "portfolio_deposit_percentage": "portfolio_deposit_percentage",
        "portfolio_cash_amount": "portfolio_cash_amount",
        "portfolio_cash_percentage": "portfolio_cash_percentage",
        "portfolio_other_amount": "portfolio_other_amount",
        "portfolio_other_percentage": "portfolio_other_percentage",
        "portfolio_fundUnit_amount": "portfolio_fund_unit_amount",
        "portfolio_fundUnit_percentage": "portfolio_fund_unit_percentage",
        "sum_percentage": "sum_percentage",
    }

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
            params = {
                "start_date": start_date, "end_date": end_date,
                "limit": page_size, "offset": offset,
            }
            if kind == "detailed" and composition_types:
                params["composition_type"] = composition_types

            payload = get_json(endpoint, params=params)
            if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                raise ValueError("ساختار پاسخ ترکیب دارایی صندوق‌ها معتبر نیست.")

            rows = payload["data"]
            with connect() as db:
                _save_raw(db, endpoint, params, payload)
                for row in rows:
                    registration_number = row.get("registration_number")
                    report_date = row.get("date")
                    subunit = row.get("fund_subunit") or "none"
                    profile = db.execute(
                        """SELECT id FROM fund_website_profiles
                           WHERE registration_number=? AND fund_subunit=?""",
                        (registration_number, subunit),
                    ).fetchone()
                    if registration_number is None or not report_date or not profile:
                        unmatched += 1
                        continue

                    if kind == "asset":
                        names = list(asset_fields)
                        values = [profile[0], report_date] + [
                            row.get(name) for name in names
                        ]
                        columns = [asset_fields[name] for name in names]
                        marks = ", ".join("?" for _ in values)
                        updates = ", ".join(
                            f"{name}=excluded.{name}" for name in columns
                        )
                        db.execute(
                            f"INSERT INTO fund_website_asset_composition "
                            f"(profile_id, report_date, {', '.join(columns)}) "
                            f"VALUES ({marks}) ON CONFLICT(profile_id, report_date) "
                            f"DO UPDATE SET {updates}",
                            values,
                        )
                    else:
                        composition_type = row.get("composition_type")
                        item_name = row.get("item_name")
                        if not composition_type or not item_name:
                            unmatched += 1
                            continue
                        db.execute(
                            """INSERT INTO fund_website_composition (
                                   profile_id, report_date, composition_type,
                                   item_name, item_percentage, item_amount
                               ) VALUES (?, ?, ?, ?, ?, ?)
                               ON CONFLICT(
                                   profile_id, report_date, composition_type, item_name
                               ) DO UPDATE SET
                                   item_percentage=excluded.item_percentage,
                                   item_amount=excluded.item_amount""",
                            (
                                profile[0], report_date, composition_type, item_name,
                                row.get("item_percentage"), row.get("item_amount"),
                            ),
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


def sync_fund_website_asset_composition(start_date, end_date, page_size=100, max_pages=1):
    """ترکیب کلی دارایی‌های صندوق‌ها را ذخیره می‌کند."""
    return sync_fund_website_composition(
        "asset", start_date, end_date, page_size, max_pages
    )


# دریافت ریسک و ترکیب دارایی صندوق‌ها
def sync_fund_metrics(kind, start_date, end_date, page_size=100, max_pages=1):
    """آلفا، بتا یا تخصیص دارایی صندوق‌ها را در بازه محدود ذخیره می‌کند."""
    from datetime import date

    date.fromisoformat(start_date)
    date.fromisoformat(end_date)
    if start_date > end_date:
        raise ValueError("تاریخ شروع نباید بعد از تاریخ پایان باشد.")
    if kind not in ("alpha_beta", "sector_beta", "asset_allocation"):
        raise ValueError("نوع داده نامعتبر است.")
    if not 1 <= page_size <= 5000 or not 1 <= max_pages <= 100:
        raise ValueError("اندازه صفحه یا تعداد صفحات نامعتبر است.")

    endpoints = {
        "alpha_beta": "/api/v2/funds/alpha-beta",
        "sector_beta": "/api/v2/funds/sector-beta",
        "asset_allocation": "/api/v2/funds/asset-allocation",
    }
    endpoint = endpoints[kind]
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
            params = {
                "start_date": start_date, "end_date": end_date,
                "limit": page_size, "offset": offset,
            }
            payload = get_json(endpoint, params=params)
            if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                raise ValueError("ساختار پاسخ اطلاعات ریسک صندوق‌ها معتبر نیست.")

            rows = payload["data"]
            with connect() as db:
                _save_raw(db, endpoint, params, payload)
                for row in rows:
                    fund = db.execute(
                        "SELECT id FROM funds WHERE investats_id = ?",
                        (row.get("investats_id"),),
                    ).fetchone()
                    report_date = row.get("date")
                    if not fund or not report_date:
                        unmatched += 1
                        continue

                    if kind == "asset_allocation":
                        db.execute(
                            """INSERT INTO fund_asset_allocations (
                                   fund_id, report_date, stock_pct, bond_pct,
                                   deposit_pct, cash_pct, other_pct, top5_pct
                               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                               ON CONFLICT(fund_id, report_date) DO UPDATE SET
                                   stock_pct=excluded.stock_pct,
                                   bond_pct=excluded.bond_pct,
                                   deposit_pct=excluded.deposit_pct,
                                   cash_pct=excluded.cash_pct,
                                   other_pct=excluded.other_pct,
                                   top5_pct=excluded.top5_pct""",
                            (
                                fund[0], report_date, row.get("stock_pct"),
                                row.get("bond_pct"), row.get("deposit_pct"),
                                row.get("cash_pct"), row.get("other_pct"),
                                row.get("top5_pct"),
                            ),
                        )
                    else:
                        benchmark = "industry" if kind == "sector_beta" else "market"
                        db.execute(
                            """INSERT INTO fund_risk_metrics (
                                   fund_id, metric_date, benchmark_type,
                                   alpha_pct, beta, industry_id, industry_name
                               ) VALUES (?, ?, ?, ?, ?, ?, ?)
                               ON CONFLICT(fund_id, metric_date, benchmark_type)
                               DO UPDATE SET
                                   alpha_pct=excluded.alpha_pct,
                                   beta=excluded.beta,
                                   industry_id=excluded.industry_id,
                                   industry_name=excluded.industry_name""",
                            (
                                fund[0], report_date, benchmark,
                                row.get("alpha_pct"), row.get("beta"),
                                row.get("industry_id"), row.get("industry"),
                            ),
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



# دریافت جریان پول حقیقی و ترکیب سرمایه‌گذاران صندوق‌ها
def sync_fund_flow_data(kind, start_date, end_date, page_size=100, max_pages=1):
    """جریان پول حقیقی یا ترکیب سرمایه‌گذاران را در بازه محدود ذخیره می‌کند."""
    from datetime import date

    date.fromisoformat(start_date)
    date.fromisoformat(end_date)
    if start_date > end_date:
        raise ValueError("تاریخ شروع نباید بعد از تاریخ پایان باشد.")
    if kind not in ("cash_flow", "investor_mix"):
        raise ValueError("نوع داده باید cash_flow یا investor_mix باشد.")
    if not 1 <= page_size <= 5000 or not 1 <= max_pages <= 100:
        raise ValueError("اندازه صفحه یا تعداد صفحات نامعتبر است.")

    endpoint = (
        "/api/v2/cash-flow/assets"
        if kind == "cash_flow" else "/api/v2/funds/investor-mix"
    )
    initialize()
    with connect() as db:
        # فقط شناسه‌هایی درخواست می‌شوند که هم صندوق و هم دارایی مرجع آن‌ها موجود است.
        asset_ids = [
            row[0] for row in db.execute(
                """SELECT f.investats_id FROM funds f
                   JOIN assets a ON a.investats_id = f.investats_id
                   ORDER BY f.investats_id"""
            ).fetchall()
        ]
        sync_id = db.execute(
            "INSERT INTO api_sync_log (endpoint, status) VALUES (?, 'running')",
            (endpoint,),
        ).lastrowid

    if not asset_ids:
        error = "هیچ صندوقی با دارایی متناظر در جدول assets پیدا نشد."
        with connect() as db:
            db.execute(
                """UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP,
                   status='failed', error_message=? WHERE id=?""",
                (error, sync_id),
            )
        return {"endpoint": endpoint, "status": "failed", "error": error}

    received = saved = unmatched = pages = 0
    incomplete = False
    try:
        # شناسه‌ها در بسته‌های کوچک ارسال می‌شوند تا URL و درخواست بیش از حد بزرگ نشود.
        for start in range(0, len(asset_ids), 50):
            batch = asset_ids[start:start + 50]
            offset = 0
            batch_pages = 0
            while batch_pages < max_pages:
                params = {
                    "investats_id": batch,
                    "start_date": start_date,
                    "end_date": end_date,
                    "limit": page_size,
                    "offset": offset,
                }
                payload = get_json(endpoint, params=params)
                if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                    raise ValueError("ساختار پاسخ جریان نقدینگی یا ترکیب سرمایه‌گذاران معتبر نیست.")

                rows = payload["data"]
                with connect() as db:
                    _save_raw(db, endpoint, params, payload)
                    for row in rows:
                        asset_id = row.get("investats_id")
                        day = row.get("date")
                        if asset_id not in batch or not day:
                            unmatched += 1
                            continue

                        fund = db.execute(
                            "SELECT id FROM funds WHERE investats_id=?",
                            (asset_id,),
                        ).fetchone()
                        if not fund:
                            unmatched += 1
                            continue

                        if kind == "cash_flow":
                            db.execute(
                                """INSERT INTO asset_cash_flows (
                                       asset_id, flow_date, buy_per_capita,
                                       sell_per_capita, individual_cash_flow,
                                       individual_buy_value, individual_sell_value
                                   ) VALUES (?, ?, ?, ?, ?, ?, ?)
                                   ON CONFLICT(asset_id, flow_date) DO UPDATE SET
                                       buy_per_capita=excluded.buy_per_capita,
                                       sell_per_capita=excluded.sell_per_capita,
                                       individual_cash_flow=excluded.individual_cash_flow,
                                       individual_buy_value=excluded.individual_buy_value,
                                       individual_sell_value=excluded.individual_sell_value""",
                                (
                                    asset_id, day, row.get("buy_per_capita"),
                                    row.get("sell_per_capita"),
                                    row.get("individual_cash_flow"),
                                    row.get("individual_buy_value"),
                                    row.get("individual_sell_value"),
                                ),
                            )
                        else:
                            db.execute(
                                """INSERT INTO fund_investor_mix (
                                       fund_id, report_date, institutional_pct, individual_pct
                                   ) VALUES (?, ?, ?, ?)
                                   ON CONFLICT(fund_id, report_date) DO UPDATE SET
                                       institutional_pct=excluded.institutional_pct,
                                       individual_pct=excluded.individual_pct""",
                                (
                                    fund[0], day, row.get("institutional_pct"),
                                    row.get("individual_pct"),
                                ),
                            )
                        saved += 1

                received += len(rows)
                pages += 1
                batch_pages += 1
                meta = payload.get("meta") or {}
                has_more = bool(meta.get("has_more"))
                if not has_more:
                    break
                next_offset = meta.get("next_offset")
                if not isinstance(next_offset, int) or next_offset <= offset:
                    raise ValueError("مقدار next_offset در پاسخ معتبر نیست.")
                offset = next_offset
            if has_more:
                incomplete = True

        status = "partial" if incomplete or unmatched else "success"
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



# دریافت پرتفوی، معاملات و گردش پرتفوی صندوق‌ها
def _portfolio_holding_key(row):
    """برای هر قلم پرتفوی یک شناسه پایدار و ساده می‌سازد."""
    return (
        row.get("holding_investats_id")
        or row.get("holding_symbol")
        or row.get("holding")
    )


def sync_fund_portfolio_data(kind, start_date, end_date, page_size=100, max_pages=1):
    """اطلاعات ماهانه پرتفوی صندوق‌ها را در بازه محدود ذخیره می‌کند."""
    from datetime import date

    date.fromisoformat(start_date)
    date.fromisoformat(end_date)
    if start_date > end_date:
        raise ValueError("تاریخ شروع نباید بعد از تاریخ پایان باشد.")
    endpoints = {
        "portfolio": "/api/v2/funds/portfolio",
        "trades": "/api/v2/funds/portfolio-trades",
        "turnover": "/api/v2/funds/portfolio-turnover",
    }
    if kind not in endpoints:
        raise ValueError("نوع داده باید portfolio، trades یا turnover باشد.")
    if not 1 <= page_size <= 5000 or not 1 <= max_pages <= 100:
        raise ValueError("اندازه صفحه یا تعداد صفحات نامعتبر است.")

    endpoint = endpoints[kind]
    initialize()
    with connect() as db:
        fund_ids = [
            row[0] for row in db.execute(
                "SELECT investats_id FROM funds ORDER BY investats_id"
            ).fetchall()
        ]
        sync_id = db.execute(
            "INSERT INTO api_sync_log (endpoint, status) VALUES (?, 'running')",
            (endpoint,),
        ).lastrowid

    if not fund_ids:
        error = "فهرست صندوق‌ها خالی است. ابتدا اطلاعات پایه را دریافت کنید."
        with connect() as db:
            db.execute(
                """UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP,
                   status='failed', error_message=? WHERE id=?""",
                (error, sync_id),
            )
        return {"endpoint": endpoint, "status": "failed", "error": error}

    received = saved = unmatched = pages = 0
    incomplete = False
    try:
        # شناسه‌ها در بسته‌های ۵۰تایی ارسال می‌شوند.
        for start in range(0, len(fund_ids), 50):
            batch = fund_ids[start:start + 50]
            offset = 0
            batch_pages = 0
            has_more = False
            while batch_pages < max_pages:
                params = {
                    "investats_id": batch,
                    "start_date": start_date,
                    "end_date": end_date,
                    "limit": page_size,
                    "offset": offset,
                }
                payload = get_json(endpoint, params=params)
                if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                    raise ValueError("ساختار پاسخ پرتفوی معتبر نیست.")

                rows = payload["data"]
                with connect() as db:
                    _save_raw(db, endpoint, params, payload)
                    for row in rows:
                        fund_key = row.get("investats_id")
                        report_date = row.get("date")
                        fund = db.execute(
                            "SELECT id FROM funds WHERE investats_id=?",
                            (fund_key,),
                        ).fetchone()
                        if fund_key not in batch or not fund or not report_date:
                            unmatched += 1
                            continue

                        if kind == "turnover":
                            db.execute(
                                """INSERT INTO fund_portfolio_turnover (
                                       fund_id, report_date, publish_date, purchases,
                                       sales, net_purchases, holdings, holdings_bought,
                                       holdings_sold, portfolio_value, turnover_pct,
                                       gross_turnover_pct
                                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                                   ON CONFLICT(fund_id, report_date) DO UPDATE SET
                                       publish_date=excluded.publish_date,
                                       purchases=excluded.purchases, sales=excluded.sales,
                                       net_purchases=excluded.net_purchases,
                                       holdings=excluded.holdings,
                                       holdings_bought=excluded.holdings_bought,
                                       holdings_sold=excluded.holdings_sold,
                                       portfolio_value=excluded.portfolio_value,
                                       turnover_pct=excluded.turnover_pct,
                                       gross_turnover_pct=excluded.gross_turnover_pct""",
                                (
                                    fund[0], report_date, row.get("publish_date"),
                                    row.get("purchases"), row.get("sales"),
                                    row.get("net_purchases"), row.get("holdings"),
                                    row.get("holdings_bought"), row.get("holdings_sold"),
                                    row.get("portfolio_value"), row.get("turnover_pct"),
                                    row.get("gross_turnover_pct"),
                                ),
                            )
                        else:
                            holding_key = _portfolio_holding_key(row)
                            if not holding_key:
                                unmatched += 1
                                continue
                            table = "fund_portfolio" if kind == "portfolio" else "fund_portfolio_trades"
                            if kind == "portfolio":
                                db.execute(
                                    """INSERT INTO fund_portfolio (
                                           fund_id, report_date, publish_date, holding_key,
                                           holding, holding_symbol, holding_investats_id,
                                           holding_group, previous_quantity,
                                           purchased_quantity, purchase_cost, sold_quantity,
                                           sale_proceeds, quantity, market_price, cost,
                                           market_value, weight
                                       ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                                       ON CONFLICT(fund_id, report_date, holding_key)
                                       DO UPDATE SET publish_date=excluded.publish_date,
                                           holding=excluded.holding,
                                           holding_symbol=excluded.holding_symbol,
                                           holding_investats_id=excluded.holding_investats_id,
                                           holding_group=excluded.holding_group,
                                           previous_quantity=excluded.previous_quantity,
                                           purchased_quantity=excluded.purchased_quantity,
                                           purchase_cost=excluded.purchase_cost,
                                           sold_quantity=excluded.sold_quantity,
                                           sale_proceeds=excluded.sale_proceeds,
                                           quantity=excluded.quantity,
                                           market_price=excluded.market_price,
                                           cost=excluded.cost,
                                           market_value=excluded.market_value,
                                           weight=excluded.weight""",
                                    (
                                        fund[0], report_date, row.get("publish_date"),
                                        holding_key, row.get("holding"),
                                        row.get("holding_symbol"),
                                        row.get("holding_investats_id"),
                                        row.get("holding_group"),
                                        row.get("previous_quantity"),
                                        row.get("purchased_quantity"),
                                        row.get("purchase_cost"), row.get("sold_quantity"),
                                        row.get("sale_proceeds"), row.get("quantity"),
                                        row.get("market_price"), row.get("cost"),
                                        row.get("market_value"), row.get("weight"),
                                    ),
                                )
                            else:
                                db.execute(
                                    """INSERT INTO fund_portfolio_trades (
                                           fund_id, report_date, publish_date, holding_key,
                                           holding, holding_symbol, holding_investats_id,
                                           holding_group, purchased_quantity, purchase_cost,
                                           sold_quantity, sale_proceeds, net_purchase,
                                           quantity, weight
                                       ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                                       ON CONFLICT(fund_id, report_date, holding_key)
                                       DO UPDATE SET publish_date=excluded.publish_date,
                                           holding=excluded.holding,
                                           holding_symbol=excluded.holding_symbol,
                                           holding_investats_id=excluded.holding_investats_id,
                                           holding_group=excluded.holding_group,
                                           purchased_quantity=excluded.purchased_quantity,
                                           purchase_cost=excluded.purchase_cost,
                                           sold_quantity=excluded.sold_quantity,
                                           sale_proceeds=excluded.sale_proceeds,
                                           net_purchase=excluded.net_purchase,
                                           quantity=excluded.quantity,
                                           weight=excluded.weight""",
                                    (
                                        fund[0], report_date, row.get("publish_date"),
                                        holding_key, row.get("holding"),
                                        row.get("holding_symbol"),
                                        row.get("holding_investats_id"),
                                        row.get("holding_group"),
                                        row.get("purchased_quantity"),
                                        row.get("purchase_cost"), row.get("sold_quantity"),
                                        row.get("sale_proceeds"), row.get("net_purchase"),
                                        row.get("quantity"), row.get("weight"),
                                    ),
                                )
                        saved += 1

                received += len(rows)
                pages += 1
                batch_pages += 1
                meta = payload.get("meta") or {}
                has_more = bool(meta.get("has_more"))
                if not has_more:
                    break
                next_offset = meta.get("next_offset")
                if not isinstance(next_offset, int) or next_offset <= offset:
                    raise ValueError("مقدار next_offset در پاسخ معتبر نیست.")
                offset = next_offset
            if has_more:
                incomplete = True

        status = "partial" if incomplete or unmatched else "success"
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


# دریافت متادیتای کامل، بازدهی عمومی و تقویم معاملاتی
def sync_selected_data(kind, start_date=None, end_date=None, page_size=500, max_pages=1):
    """دریافت یکی از داده‌های انتخاب‌شده و ذخیره آن در SQLite."""
    from datetime import date

    allowed = ("metadata", "returns", "returns_live", "trading_days")
    if kind not in allowed:
        raise ValueError("نوع داده نامعتبر است.")
    if not 1 <= page_size <= 5000 or not 1 <= max_pages <= 100:
        raise ValueError("اندازه صفحه یا تعداد صفحات نامعتبر است.")
    if kind in ("returns", "trading_days"):
        if not start_date or not end_date:
            raise ValueError("تاریخ شروع و پایان اجباری است.")
        date.fromisoformat(start_date)
        date.fromisoformat(end_date)
        if start_date > end_date:
            raise ValueError("تاریخ شروع نباید بعد از پایان باشد.")

    endpoints = {
        "metadata": "/api/v2/funds/metadata",
        "returns": "/api/v2/returns",
        "returns_live": "/api/v2/returns/live",
        "trading_days": "/api/v2/trading-days",
    }
    endpoint = endpoints[kind]
    initialize()

    with connect() as db:
        sync_id = db.execute(
            "INSERT INTO api_sync_log (endpoint, status) VALUES (?, 'running')",
            (endpoint,),
        ).lastrowid

    received = saved = unmatched = pages = 0
    partial = False
    try:
        with connect() as db:
            ids = [row[0] for row in db.execute(
                "SELECT investats_id FROM funds ORDER BY investats_id"
            ).fetchall()]

        # مسیرهای وابسته به صندوق فقط برای شناسه‌های شناخته‌شده فراخوانی می‌شوند.
        batches = [ids[i:i + 50] for i in range(0, len(ids), 50)]
        if kind in ("metadata", "returns", "returns_live") and not batches:
            raise ValueError("ابتدا اطلاعات پایه صندوق‌ها را دریافت کنید.")
        if kind == "trading_days":
            batches = [[]]

        for batch in batches:
            offset = 0
            batch_pages = 0
            while batch_pages < max_pages:
                params = {"limit": page_size, "offset": offset}
                if batch:
                    params["investats_id"] = batch
                if start_date:
                    params["start_date"] = start_date
                if end_date:
                    params["end_date"] = end_date

                payload = get_json(endpoint, params=params)
                if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                    raise ValueError(f"ساختار پاسخ {endpoint} معتبر نیست.")
                rows = payload["data"]
                meta = payload.get("meta") or {}

                with connect() as db:
                    _save_raw(db, endpoint, params, payload)
                    for row in rows:
                        asset_id = row.get("investats_id")
                        day = row.get("date")
                        if kind == "metadata":
                            fund = db.execute(
                                "SELECT id FROM funds WHERE investats_id = ?",
                                (asset_id,),
                            ).fetchone()
                            if not fund:
                                unmatched += 1
                                continue
                            db.execute(
                                """INSERT INTO fund_metadata (
                                       fund_id, initiation_date, manager_registration_number,
                                       custodian, guarantor, auditor, website, fund_type_id, codal_symbol
                                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                                   ON CONFLICT(fund_id) DO UPDATE SET
                                       initiation_date=excluded.initiation_date,
                                       manager_registration_number=excluded.manager_registration_number,
                                       custodian=excluded.custodian,
                                       guarantor=excluded.guarantor,
                                       auditor=excluded.auditor,
                                       website=excluded.website,
                                       fund_type_id=excluded.fund_type_id,
                                       codal_symbol=excluded.codal_symbol""",
                                (fund[0], row.get("initiation_date"),
                                 row.get("manager_registration_number"), row.get("custodian"),
                                 row.get("guarantor"), row.get("auditor"), row.get("website"),
                                 row.get("fund_type_id"), row.get("codal_symbol")),
                            )
                        elif kind == "returns":
                            asset = db.execute(
                                "SELECT 1 FROM assets WHERE investats_id = ?", (asset_id,)
                            ).fetchone()
                            if not asset or not day:
                                unmatched += 1
                                continue
                            db.execute(
                                """INSERT INTO asset_returns (
                                       asset_id, return_date, close, return_1d, return_7d,
                                       return_30d, return_90d, return_180d, return_365d,
                                       return_week, return_month, return_quarter,
                                       return_six_month, return_year
                                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                                   ON CONFLICT(asset_id, return_date) DO UPDATE SET
                                       close=excluded.close, return_1d=excluded.return_1d,
                                       return_7d=excluded.return_7d, return_30d=excluded.return_30d,
                                       return_90d=excluded.return_90d, return_180d=excluded.return_180d,
                                       return_365d=excluded.return_365d, return_week=excluded.return_week,
                                       return_month=excluded.return_month, return_quarter=excluded.return_quarter,
                                       return_six_month=excluded.return_six_month, return_year=excluded.return_year""",
                                (asset_id, day, row.get("close"), row.get("return_1d"),
                                 row.get("return_7d"), row.get("return_30d"), row.get("return_90d"),
                                 row.get("return_180d"), row.get("return_365d"), row.get("return_week"),
                                 row.get("return_month"), row.get("return_quarter"),
                                 row.get("return_six_month"), row.get("return_year")),
                            )
                        elif kind == "returns_live":
                            if not asset_id:
                                unmatched += 1
                                continue
                            db.execute(
                                """INSERT INTO asset_returns_live (
                                       asset_id, updated_at, close, return_1d, return_week,
                                       return_month, return_quarter, return_six_month, return_year
                                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                                   ON CONFLICT(asset_id) DO UPDATE SET
                                       updated_at=excluded.updated_at, close=excluded.close,
                                       return_1d=excluded.return_1d, return_week=excluded.return_week,
                                       return_month=excluded.return_month, return_quarter=excluded.return_quarter,
                                       return_six_month=excluded.return_six_month, return_year=excluded.return_year""",
                                (asset_id, row.get("updated_at"), row.get("close"),
                                 row.get("return_1d"), row.get("return_week"), row.get("return_month"),
                                 row.get("return_quarter"), row.get("return_six_month"), row.get("return_year")),
                            )
                        else:
                            if not day:
                                unmatched += 1
                                continue
                            db.execute(
                                "INSERT OR IGNORE INTO trading_days (trade_date) VALUES (?)",
                                (day,),
                            )
                        saved += 1

                received += len(rows)
                pages += 1
                batch_pages += 1
                has_more = bool(meta.get("has_more"))
                if not has_more:
                    break
                next_offset = meta.get("next_offset")
                if not isinstance(next_offset, int) or next_offset <= offset:
                    raise ValueError(f"مقدار next_offset در {endpoint} معتبر نیست.")
                offset = next_offset
            if has_more:
                partial = True

        status = "partial" if unmatched or partial else "success"
        with connect() as db:
            db.execute(
                """UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP,
                   status=?, rows_received=? WHERE id=?""",
                (status, received, sync_id),
            )
        return {"endpoint": endpoint, "status": status, "rows": received,
                "saved": saved, "unmatched": unmatched, "pages": pages}
    except Exception as exc:
        with connect() as db:
            db.execute(
                """UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP,
                   status='failed', rows_received=?, error_message=? WHERE id=?""",
                (received, str(exc)[:1000], sync_id),
            )
        return {"endpoint": endpoint, "status": "failed", "error": str(exc)}


# دریافت حباب، ارزش معاملات و جریان نقدینگی زنده
def sync_market_data(kind, start_date=None, end_date=None, page_size=500, max_pages=1):
    """دریافت حباب، OHLCV یا آخرین تصویر جریان پول صندوق‌ها."""
    from datetime import date

    endpoints = {
        "price_bubble": "/api/v2/funds/price-bubble",
        "price_bubble_live": "/api/v2/funds/price-bubble/live",
        "gold_bubble": "/api/v2/funds/gold-bubble",
        "gold_bubble_live": "/api/v2/funds/gold-bubble/live",
        "silver_bubble": "/api/v2/funds/silver-bubble",
        "silver_bubble_live": "/api/v2/funds/silver-bubble/live",
        "ohlcv": "/api/v2/ohlcv",
        "ohlcv_live": "/api/v2/ohlcv/live",
        "cash_flow_live": "/api/v2/cash-flow/assets/live",
    }
    if kind not in endpoints:
        raise ValueError("نوع داده نامعتبر است.")
    if not 1 <= page_size <= 5000 or not 1 <= max_pages <= 100:
        raise ValueError("اندازه صفحه یا تعداد صفحات نامعتبر است.")
    historical = kind in ("price_bubble", "gold_bubble", "silver_bubble", "ohlcv")
    if historical:
        if not start_date or not end_date:
            raise ValueError("تاریخ شروع و پایان اجباری است.")
        date.fromisoformat(start_date)
        date.fromisoformat(end_date)
        if start_date > end_date:
            raise ValueError("تاریخ شروع نباید بعد از پایان باشد.")

    endpoint = endpoints[kind]
    initialize()
    with connect() as db:
        sync_id = db.execute(
            "INSERT INTO api_sync_log (endpoint, status) VALUES (?, 'running')",
            (endpoint,),
        ).lastrowid

    received = saved = unmatched = pages = 0
    partial = False
    try:
        with connect() as db:
            ids = [row[0] for row in db.execute(
                "SELECT investats_id FROM funds ORDER BY investats_id"
            ).fetchall()]
        if not ids:
            raise ValueError("ابتدا فهرست صندوق‌ها را دریافت کنید.")

        for start in range(0, len(ids), 50):
            batch = ids[start:start + 50]
            offset = 0
            batch_pages = 0
            while batch_pages < max_pages:
                params = {"investats_id": batch, "limit": page_size, "offset": offset}
                if historical:
                    params.update({"start_date": start_date, "end_date": end_date})
                if kind == "ohlcv":
                    params["interval"] = "1d"

                payload = get_json(endpoint, params=params)
                if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                    raise ValueError(f"ساختار پاسخ {endpoint} معتبر نیست.")
                rows = payload["data"]
                meta = payload.get("meta") or {}

                with connect() as db:
                    _save_raw(db, endpoint, params, payload)
                    for row in rows:
                        asset_id = row.get("investats_id")
                        day = row.get("date")
                        if not asset_id:
                            unmatched += 1
                            continue
                        exists = db.execute(
                            "SELECT 1 FROM assets WHERE investats_id=?", (asset_id,)
                        ).fetchone()
                        if not exists:
                            unmatched += 1
                            continue

                        if kind.startswith("price_bubble"):
                            if not day:
                                unmatched += 1
                                continue
                            db.execute(
                                """INSERT INTO fund_price_bubbles (fund_id, bubble_date, bubble_pct)
                                   SELECT id, ?, ? FROM funds WHERE investats_id=?
                                   ON CONFLICT(fund_id, bubble_date) DO UPDATE SET
                                   bubble_pct=excluded.bubble_pct""",
                                (day, row.get("bubble"), asset_id),
                            )
                        elif kind.startswith("gold_bubble") or kind.startswith("silver_bubble"):
                            if not day:
                                unmatched += 1
                                continue
                            metal = "gold" if kind.startswith("gold") else "silver"
                            db.execute(
                                """INSERT INTO fund_metal_bubbles (
                                       fund_id, bubble_date, metal_type, close, redemption_nav,
                                       coin_bubble, bar_bubble, silver_bubble, coin_weight_pct,
                                       bar_weight_pct, silver_weight_pct, price_bubble,
                                       inherent_bubble, total_bubble
                                   )
                                   SELECT id, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                                   FROM funds WHERE investats_id=?
                                   ON CONFLICT(fund_id, bubble_date, metal_type) DO UPDATE SET
                                       close=excluded.close, redemption_nav=excluded.redemption_nav,
                                       coin_bubble=excluded.coin_bubble, bar_bubble=excluded.bar_bubble,
                                       silver_bubble=excluded.silver_bubble,
                                       coin_weight_pct=excluded.coin_weight_pct,
                                       bar_weight_pct=excluded.bar_weight_pct,
                                       silver_weight_pct=excluded.silver_weight_pct,
                                       price_bubble=excluded.price_bubble,
                                       inherent_bubble=excluded.inherent_bubble,
                                       total_bubble=excluded.total_bubble""",
                                (day, metal, row.get("close"), row.get("redemption_nav"),
                                 row.get("gold_coin_bubble"), row.get("gold_bar_bubble"),
                                 row.get("silver_bar_bubble"), row.get("coin_weight_pct"),
                                 row.get("bar_weight_pct"), row.get("silver_weight_pct"),
                                 row.get("price_bubble"), row.get("inherent_bubble"),
                                 row.get("total_bubble"), asset_id),
                            )
                        elif kind in ("ohlcv", "ohlcv_live"):
                            if not day:
                                unmatched += 1
                                continue
                            db.execute(
                                """INSERT INTO asset_ohlcv (
                                       asset_id, candle_date, interval, open, high, low, close,
                                       final_price, change_price, volume, volume_value,
                                       transaction_count, updated_at
                                   ) VALUES (?, ?, '1d', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                                   ON CONFLICT(asset_id, candle_date, interval) DO UPDATE SET
                                       open=excluded.open, high=excluded.high, low=excluded.low,
                                       close=excluded.close, final_price=excluded.final_price,
                                       change_price=excluded.change_price, volume=excluded.volume,
                                       volume_value=excluded.volume_value,
                                       transaction_count=excluded.transaction_count,
                                       updated_at=excluded.updated_at""",
                                (asset_id, day, row.get("open"), row.get("high"), row.get("low"),
                                 row.get("close"), row.get("final_price"), row.get("change_price"),
                                 row.get("volume"), row.get("volume_value"),
                                 row.get("transaction_count"), row.get("updated_at")),
                            )
                        else:
                            db.execute(
                                """INSERT INTO asset_cash_flows_live (
                                       asset_id, updated_at, flow_date, buy_per_capita,
                                       sell_per_capita, individual_cash_flow,
                                       individual_buy_value, individual_sell_value
                                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                                   ON CONFLICT(asset_id) DO UPDATE SET
                                       updated_at=excluded.updated_at, flow_date=excluded.flow_date,
                                       buy_per_capita=excluded.buy_per_capita,
                                       sell_per_capita=excluded.sell_per_capita,
                                       individual_cash_flow=excluded.individual_cash_flow,
                                       individual_buy_value=excluded.individual_buy_value,
                                       individual_sell_value=excluded.individual_sell_value""",
                                (asset_id, row.get("updated_at"), day, row.get("buy_per_capita"),
                                 row.get("sell_per_capita"), row.get("individual_cash_flow"),
                                 row.get("individual_buy_value"), row.get("individual_sell_value")),
                            )
                        saved += 1

                received += len(rows)
                pages += 1
                batch_pages += 1
                has_more = bool(meta.get("has_more"))
                if not has_more:
                    break
                next_offset = meta.get("next_offset")
                if not isinstance(next_offset, int) or next_offset <= offset:
                    raise ValueError(f"مقدار next_offset در {endpoint} معتبر نیست.")
                offset = next_offset
            if has_more:
                partial = True

        status = "partial" if unmatched or partial else "success"
        with connect() as db:
            db.execute(
                """UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP,
                   status=?, rows_received=? WHERE id=?""",
                (status, received, sync_id),
            )
        return {"endpoint": endpoint, "status": status, "rows": received,
                "saved": saved, "unmatched": unmatched, "pages": pages}
    except Exception as exc:
        with connect() as db:
            db.execute(
                """UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP,
                   status='failed', rows_received=?, error_message=? WHERE id=?""",
                (received, str(exc)[:1000], sync_id),
            )
        return {"endpoint": endpoint, "status": "failed", "error": str(exc)}
