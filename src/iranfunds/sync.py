"""دریافت و ذخیره آخرین داده‌های موردنیاز صندوق‌ها از Investats."""
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

from .api import get_json
from .database import connect, initialize



# دریافت موازی آخرین رکورد هر صندوق، بدون صفحه‌بندی تاریخچه
SNAPSHOT_MAX_WORKERS = 8
SNAPSHOT_MIN_INTERVAL = 0.12


def _fetch_latest_fund_rows(endpoint, fund_ids, allow_known_response_ids=False):
    """برای هر صندوق فقط یک ردیف با جدیدترین تاریخ درخواست می‌کند."""
    pace_lock = threading.Lock()
    next_request_at = [0.0]

    def fetch_one(fund_id):
        # فاصله سراسری درخواست‌ها کمتر از سقف اعلام‌شده API نمی‌شود.
        with pace_lock:
            wait = next_request_at[0] - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            next_request_at[0] = time.monotonic() + SNAPSHOT_MIN_INTERVAL

        payload = get_json(endpoint, params={
            "investats_id": [fund_id],
            "limit": 1,
            "offset": 0,
            "sort": "-date",
        })
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
            raise ValueError("ساختار پاسخ API معتبر نیست.")
        rows = payload["data"]
        if len(rows) > 1:
            raise ValueError("API با وجود limit=1 بیش از یک ردیف برگرداند.")
        if not rows:
            return None
        row = rows[0]
        if str(row.get("investats_id")) != str(fund_id):
            known_ids = {str(value) for value in fund_ids}
            if not allow_known_response_ids or str(row.get("investats_id")) not in known_ids:
                raise ValueError(
                    f"شناسه پاسخ ({row.get('investats_id')!r}) با شناسه درخواستی ({fund_id!r}) یکسان نیست."
                )
            row = dict(row)
            row["_requested_investats_id"] = str(fund_id)
        if not row.get("date"):
            raise ValueError("تاریخ آخرین رکورد در پاسخ وجود ندارد.")
        return row

    rows, errors = [], []
    if not fund_ids:
        return rows, errors
    with ThreadPoolExecutor(max_workers=min(SNAPSHOT_MAX_WORKERS, len(fund_ids))) as pool:
        futures = {pool.submit(fetch_one, fund_id): fund_id for fund_id in fund_ids}
        for future in as_completed(futures):
            fund_id = futures[future]
            try:
                row = future.result()
                if row is not None:
                    rows.append(row)
            except Exception as exc:
                errors.append(f"{fund_id}: {str(exc)[:250]}")
    return rows, errors

ENDPOINTS = {
    "categories": "/api/v2/funds/categories",
    "funds": "/api/v2/funds",
    "assets": "/api/v2/assets",
}
def _save_categories(db, rows):
    for row in rows:
        category_id = row.get("category_id")
        name = row.get("name")
        if category_id is None or not name:
            continue

        # هر شناسه یک دسته اصلی دارد و نام‌های دیگر در جدول جدا ذخیره می‌شوند.
        db.execute(
            """INSERT INTO fund_categories (category_id, name, fund_count)
               VALUES (?, ?, ?)
               ON CONFLICT(category_id) DO UPDATE SET
                   fund_count = excluded.fund_count""",
            (category_id, name, row.get("funds")),
        )
        db.execute(
            """INSERT INTO fund_category_names (category_id, name, fund_count)
               VALUES (?, ?, ?)
               ON CONFLICT(category_id, name) DO UPDATE SET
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


def _sync_endpoint(name, endpoint, page_size, max_pages, asset_types=None, pause_seconds=0):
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
        batches = [ids[i:i + 10] for i in range(0, len(ids), 10)]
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
            while True:
                params = dict(params_base, offset=offset)
                if batch:
                    params["investats_id"] = batch
                payload = get_json(endpoint, params=params)
                if pause_seconds > 0:
                    time.sleep(pause_seconds)
                if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                    raise ValueError(f"Unexpected response shape from {endpoint}: expected data[]")
                rows = payload["data"]
                meta = payload.get("meta") or {}
                with connect() as db:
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


def sync_reference_data(page_size=100, max_pages=1, asset_types=None, pause_seconds=0):
    """دریافت تعداد محدودی صفحه از دسته‌ها، صندوق‌ها و دارایی‌ها.

    به‌صورت پیش‌فرض از هر مسیر فقط یک صفحه دریافت می‌شود.
    """
    if not 1 <= page_size <= 5000:
        raise ValueError("page_size must be between 1 and 5000")

    initialize()
    results = []
    for name in ("categories", "funds", "assets"):
        results.append(
            _sync_endpoint(
                name, ENDPOINTS[name], page_size, max_pages, asset_types,
                pause_seconds,
            )
        )
    return results


# دریافت آخرین گزارش AUM هر صندوق

def sync_fund_history(kind, start_date=None, end_date=None, page_size=100, max_pages=1, pause_seconds=0):
    """فقط آخرین گزارش AUM هر صندوق را با درخواست limit=1 دریافت می‌کند."""
    if kind != "aum":
        raise ValueError("نوع داده فقط aum است.")
    if start_date or end_date:
        raise ValueError("دریافت تاریخچه AUM غیرفعال است؛ فقط آخرین snapshot مجاز است.")
    if not 1 <= page_size <= 5000:
        raise ValueError("اندازه صفحه نامعتبر است.")

    endpoint = "/api/v2/funds/aum"
    fields = "redemption_nav, units, aum, aum_usd, nav_return, net_fund_flow"
    initialize()
    with connect() as db:
        fund_ids = [row[0] for row in db.execute(
            "SELECT investats_id FROM funds ORDER BY investats_id"
        ).fetchall()]
        sync_id = db.execute(
            "INSERT INTO api_sync_log (endpoint, status) VALUES (?, 'running')",
            (endpoint,),
        ).lastrowid

    if not fund_ids:
        error = "فهرست صندوق‌ها خالی است."
        with connect() as db:
            db.execute(
                "UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP, status='failed', error_message=? WHERE id=?",
                (error, sync_id),
            )
        return {"endpoint": endpoint, "status": "failed", "error": error}

    try:
        rows, errors = _fetch_latest_fund_rows(endpoint, fund_ids)
        saved = 0
        with connect() as db:
            for row in rows:
                fund = db.execute(
                    "SELECT id FROM funds WHERE investats_id=?",
                    (row["investats_id"],),
                ).fetchone()
                if not fund:
                    continue
                values = [fund[0], row["date"]] + [row.get(field.strip()) for field in fields.split(",")]
                marks = ", ".join("?" for _ in values)
                updates = ", ".join(f"{field.strip()}=excluded.{field.strip()}" for field in fields.split(","))
                db.execute(
                    f"INSERT INTO fund_aum (fund_id, report_date, {fields}) "
                    f"VALUES ({marks}) ON CONFLICT(fund_id, report_date) DO UPDATE SET {updates}",
                    values,
                )
                db.execute(
                    "DELETE FROM fund_aum WHERE fund_id=? AND report_date < ?",
                    (fund[0], row["date"]),
                )
                saved += 1
            status = "partial" if errors else "success"
            db.execute(
                "UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP, status=?, rows_received=?, error_message=? WHERE id=?",
                (status, len(rows), "\n".join(errors)[:1000] or None, sync_id),
            )
        return {
            "endpoint": endpoint, "status": status, "rows": len(rows),
            "saved": saved, "pages": len(fund_ids), "failed_funds": len(errors),
        }
    except Exception as exc:
        with connect() as db:
            db.execute(
                "UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP, status='failed', error_message=? WHERE id=?",
                (str(exc)[:1000], sync_id),
            )
        return {"endpoint": endpoint, "status": "failed", "error": str(exc)}


# دریافت فهرست صندوق‌های دارای اطلاعات وب‌سایتی
def sync_fund_website_profiles(page_size=100, max_pages=1):
    """فهرست پوشش وب‌سایت صندوق‌ها را ذخیره می‌کند."""
    if not 1 <= page_size <= 5000:
        raise ValueError("اندازه صفحه نامعتبر است.")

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
        while True:
            params = {"limit": page_size, "offset": offset}
            payload = get_json(endpoint, params=params)
            if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                raise ValueError("ساختار پاسخ فهرست صندوق‌های وب‌سایتی معتبر نیست.")

            rows = payload["data"]
            with connect() as db:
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
                               days, fund_id
                           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                           ON CONFLICT(registration_number, fund_subunit) DO UPDATE SET
                               fund_name=excluded.fund_name,
                               ins_code=excluded.ins_code,
                               source_site=excluded.source_site,
                               scraper_type=excluded.scraper_type,
                               first_date=excluded.first_date,
                               last_date=excluded.last_date,
                               days=excluded.days,
                               fund_id=excluded.fund_id""",
                        (
                            registration_number, subunit, row.get("fund_name"),
                            row.get("ins_code"), row.get("source_site"),
                            row.get("scraper_type"), row.get("first_date"),
                            row.get("last_date"), row.get("days"), fund_id,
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
    if not 1 <= page_size <= 5000:
        raise ValueError("اندازه صفحه نامعتبر است.")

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
        previous = db.execute(
            """SELECT 1 FROM api_sync_coverage
               WHERE endpoint=? AND start_date=? AND end_date=?""",
            (endpoint, start_date, end_date),
        ).fetchone()
        if previous:
            return {"endpoint": endpoint, "status": "skipped",
                    "reason": "این بازه قبلاً کامل دریافت شده است."}
        sync_id = db.execute(
            "INSERT INTO api_sync_log (endpoint, status) VALUES (?, 'running')",
            (endpoint,),
        ).lastrowid

    received = saved = ignored = pages = 0
    has_more = False
    try:
        offset = 0
        while True:
            params = {
                "start_date": start_date, "end_date": end_date,
                "limit": page_size, "offset": offset,
            }
            payload = get_json(endpoint, params=params)
            if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                raise ValueError("ساختار پاسخ NAV وب‌سایت صندوق‌ها معتبر نیست.")

            rows = payload["data"]
            with connect() as db:
                for row in rows:
                    registration_number = row.get("registration_number")
                    nav_date = row.get("date")
                    if registration_number is None or not nav_date:
                        ignored += 1
                        continue
                    subunit = row.get("fund_subunit") or "none"
                    profile = db.execute(
                        """SELECT id FROM fund_website_profiles
                           WHERE registration_number=? AND fund_subunit=?""",
                        (registration_number, subunit),
                    ).fetchone()
                    if not profile:
                        ignored += 1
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

        status = "partial" if has_more else "success"
        with connect() as db:
            db.execute(
                """UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP,
                   status=?, rows_received=? WHERE id=?""",
                (status, received, sync_id),
            )
            if status == "success":
                db.execute(
                    """INSERT OR IGNORE INTO api_sync_coverage
                       (endpoint, start_date, end_date) VALUES (?, ?, ?)""",
                    (endpoint, start_date, end_date),
                )
        return {
            "endpoint": endpoint, "status": status, "rows": received,
            "saved": saved, "unmatched": 0, "ignored": ignored,
            "pages": pages,
        }
    except Exception as exc:
        with connect() as db:
            db.execute(
                """UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP,
                   status='failed', rows_received=?, error_message=? WHERE id=?""",
                (received, str(exc)[:1000], sync_id),
            )
        return {"endpoint": endpoint, "status": "failed", "error": str(exc)}


# دریافت آخرین ریسک و تخصیص دارایی هر صندوق

def sync_fund_metrics(kind, start_date=None, end_date=None, page_size=100, max_pages=1, pause_seconds=0):
    """آخرین آلفا/بتا یا تخصیص دارایی هر صندوق را بدون تاریخچه دریافت می‌کند."""
    if start_date or end_date:
        raise ValueError("دریافت تاریخچه این شاخص‌ها غیرفعال است؛ فقط آخرین snapshot مجاز است.")
    if kind not in ("alpha_beta", "sector_beta", "asset_allocation"):
        raise ValueError("نوع داده نامعتبر است.")
    if not 1 <= page_size <= 5000:
        raise ValueError("اندازه صفحه نامعتبر است.")

    endpoints = {
        "alpha_beta": "/api/v2/funds/alpha-beta",
        "sector_beta": "/api/v2/funds/sector-beta",
        "asset_allocation": "/api/v2/funds/asset-allocation",
    }
    endpoint = endpoints[kind]
    initialize()
    with connect() as db:
        fund_rows = db.execute(
            "SELECT id, investats_id FROM funds ORDER BY investats_id"
        ).fetchall()
        fund_map = {row[1]: row[0] for row in fund_rows}
        sync_id = db.execute(
            "INSERT INTO api_sync_log (endpoint, status) VALUES (?, 'running')",
            (endpoint,),
        ).lastrowid

    if not fund_map:
        error = "فهرست صندوق‌ها خالی است."
        with connect() as db:
            db.execute(
                "UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP, status='failed', error_message=? WHERE id=?",
                (error, sync_id),
            )
        return {"endpoint": endpoint, "status": "failed", "error": error}

    try:
        rows, errors = _fetch_latest_fund_rows(
            endpoint, list(fund_map.keys()),
            allow_known_response_ids=(kind == "asset_allocation"),
        )
        redirected = [row for row in rows if row.get("_requested_investats_id")]
        if kind == "asset_allocation":
            unique_rows = {}
            conflicted_ids = set()
            for row in rows:
                response_id = str(row["investats_id"])
                if response_id in conflicted_ids:
                    continue
                previous = unique_rows.get(response_id)
                if previous is None:
                    unique_rows[response_id] = row
                elif (
                    {key: value for key, value in previous.items() if key != "_requested_investats_id"}
                    != {key: value for key, value in row.items() if key != "_requested_investats_id"}
                ):
                    unique_rows.pop(response_id, None)
                    conflicted_ids.add(response_id)
                    errors.append(f"{response_id}: چند پاسخ ناسازگار از درخواست‌های مختلف دریافت شد.")
            rows = list(unique_rows.values())
        saved = 0
        with connect() as db:
            for row in rows:
                fund_id = fund_map[str(row["investats_id"])]
                report_date = row["date"]
                if kind == "asset_allocation":
                    db.execute(
                        """INSERT INTO fund_asset_allocations (
                               fund_id, report_date, stock_pct, bond_pct,
                               deposit_pct, cash_pct, other_pct, top5_pct
                           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                           ON CONFLICT(fund_id, report_date) DO UPDATE SET
                               stock_pct=excluded.stock_pct, bond_pct=excluded.bond_pct,
                               deposit_pct=excluded.deposit_pct, cash_pct=excluded.cash_pct,
                               other_pct=excluded.other_pct, top5_pct=excluded.top5_pct""",
                        (fund_id, report_date, row.get("stock_pct"), row.get("bond_pct"),
                         row.get("deposit_pct"), row.get("cash_pct"), row.get("other_pct"),
                         row.get("top5_pct")),
                    )
                    db.execute(
                        "DELETE FROM fund_asset_allocations WHERE fund_id=? AND report_date < ?",
                        (fund_id, report_date),
                    )
                else:
                    benchmark = "industry" if kind == "sector_beta" else "market"
                    db.execute(
                        """INSERT INTO fund_risk_metrics (
                               fund_id, metric_date, benchmark_type, alpha_pct, beta,
                               industry_id, industry_name
                           ) VALUES (?, ?, ?, ?, ?, ?, ?)
                           ON CONFLICT(fund_id, metric_date, benchmark_type) DO UPDATE SET
                               alpha_pct=excluded.alpha_pct, beta=excluded.beta,
                               industry_id=excluded.industry_id, industry_name=excluded.industry_name""",
                        (fund_id, report_date, benchmark, row.get("alpha_pct"), row.get("beta"),
                         row.get("industry_id"), row.get("industry")),
                    )
                    db.execute(
                        "DELETE FROM fund_risk_metrics WHERE fund_id=? AND benchmark_type=? AND metric_date < ?",
                        (fund_id, benchmark, report_date),
                    )
                saved += 1

            status = "partial" if errors else "success"
            db.execute(
                "UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP, status=?, rows_received=?, error_message=? WHERE id=?",
                (status, len(rows), "\n".join(errors)[:1000] or None, sync_id),
            )
        return {
            "endpoint": endpoint, "status": status, "rows": len(rows),
            "saved": saved, "pages": len(fund_map), "failed_funds": len(errors),
            "redirected_responses": len(redirected),
        }
    except Exception as exc:
        with connect() as db:
            db.execute(
                "UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP, status='failed', error_message=? WHERE id=?",
                (str(exc)[:1000], sync_id),
            )
        return {"endpoint": endpoint, "status": "failed", "error": str(exc)}


# دریافت جریان پول حقیقی و ترکیب سرمایه‌گذاران صندوق‌ها
def sync_fund_flow_data(kind, start_date, end_date, page_size=100, max_pages=1, pause_seconds=0):
    """جریان نقدینگی حقیقی صندوق‌ها را در بازه محدود ذخیره می‌کند."""
    from datetime import date
    if kind != "cash_flow":
        raise ValueError("نوع داده فقط cash_flow است.")
    date.fromisoformat(start_date)
    date.fromisoformat(end_date)
    if start_date > end_date:
        raise ValueError("تاریخ شروع نباید بعد از تاریخ پایان باشد.")
    if not 1 <= page_size <= 5000:
        raise ValueError("اندازه صفحه نامعتبر است.")
    endpoint = "/api/v2/cash-flow/assets"
    initialize()
    with connect() as db:
        previous = db.execute(
            """SELECT 1 FROM api_sync_coverage
               WHERE endpoint=? AND start_date=? AND end_date=?""",
            (endpoint, start_date, end_date),
        ).fetchone()
        if previous:
            return {"endpoint": endpoint, "status": "skipped",
                    "reason": "این بازه قبلاً کامل دریافت شده است."}
        ids = [r[0] for r in db.execute(
            """SELECT f.investats_id FROM funds f JOIN assets a
               ON a.investats_id=f.investats_id ORDER BY f.investats_id"""
        ).fetchall()]
        sync_id = db.execute(
            "INSERT INTO api_sync_log (endpoint, status) VALUES (?, 'running')",
            (endpoint,),
        ).lastrowid
    if not ids:
        error = "هیچ صندوقی با دارایی متناظر در جدول assets پیدا نشد."
        with connect() as db:
            db.execute("UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP, status='failed', error_message=? WHERE id=?", (error, sync_id))
        return {"endpoint": endpoint, "status": "failed", "error": error}
    received = saved = unmatched = pages = 0
    incomplete = False
    try:
        for start in range(0, len(ids), 50):
            batch, offset, batch_pages = ids[start:start + 50], 0, 0
            batch_latest = set()
            while True:
                params = {"investats_id": batch, "start_date": start_date,
                          "end_date": end_date, "limit": page_size, "offset": offset}
                payload = get_json(endpoint, params=params)
                if pause_seconds > 0:
                    time.sleep(pause_seconds)
                if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                    raise ValueError("ساختار پاسخ جریان نقدینگی معتبر نیست.")
                rows = payload["data"]
                with connect() as db:
                    for row in rows:
                        asset_id, day = row.get("investats_id"), row.get("date")
                        if asset_id not in batch or not day:
                            unmatched += 1
                            continue
                        db.execute(
                            """INSERT INTO asset_cash_flows (
                                asset_id, flow_date, buy_per_capita, sell_per_capita,
                                individual_cash_flow, individual_buy_value, individual_sell_value
                            ) VALUES (?, ?, ?, ?, ?, ?, ?)
                            ON CONFLICT(asset_id, flow_date) DO UPDATE SET
                                buy_per_capita=excluded.buy_per_capita,
                                sell_per_capita=excluded.sell_per_capita,
                                individual_cash_flow=excluded.individual_cash_flow,
                                individual_buy_value=excluded.individual_buy_value,
                                individual_sell_value=excluded.individual_sell_value""",
                            (asset_id, day, row.get("buy_per_capita"), row.get("sell_per_capita"),
                             row.get("individual_cash_flow"), row.get("individual_buy_value"),
                             row.get("individual_sell_value")),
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
        status = "partial" if incomplete else "success"
        with connect() as db:
            db.execute("UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP, status=?, rows_received=? WHERE id=?",
                       (status, received, sync_id))
            if status == "success":
                db.execute(
                    """INSERT OR IGNORE INTO api_sync_coverage
                       (endpoint, start_date, end_date) VALUES (?, ?, ?)""",
                    (endpoint, start_date, end_date),
                )
        return {"endpoint": endpoint, "status": status, "rows": received,
                "saved": saved, "unmatched": unmatched, "pages": pages}
    except Exception as exc:
        with connect() as db:
            db.execute("UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP, status='failed', rows_received=?, error_message=? WHERE id=?",
                       (received, str(exc)[:1000], sync_id))
        return {"endpoint": endpoint, "status": "failed", "error": str(exc)}


# دریافت پرتفوی، معاملات و گردش پرتفوی صندوق‌ها
def _portfolio_holding_key(row):
    """برای هر قلم پرتفوی یک شناسه پایدار و ساده می‌سازد."""
    return (
        row.get("holding_investats_id")
        or row.get("holding_symbol")
        or row.get("holding")
    )



def _sync_latest_portfolio_snapshot(endpoint, page_size=5000):
    """برای هر صندوق فقط اقلام آخرین تاریخ گزارش پرتفوی را دریافت می‌کند."""
    initialize()
    with connect() as db:
        ids = [r[0] for r in db.execute(
            "SELECT investats_id FROM funds ORDER BY investats_id"
        ).fetchall()]
        sync_id = db.execute(
            "INSERT INTO api_sync_log (endpoint, status) VALUES (?, 'running')",
            (endpoint,),
        ).lastrowid
    if not ids:
        error = "فهرست صندوق‌ها خالی است."
        with connect() as db:
            db.execute("UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP, status='failed', error_message=? WHERE id=?", (error, sync_id))
        return {"endpoint": endpoint, "status": "failed", "error": error}

    pace_lock = threading.Lock()
    next_request_at = [0.0]
    def paced_get(params):
        with pace_lock:
            wait = next_request_at[0] - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            next_request_at[0] = time.monotonic() + SNAPSHOT_MIN_INTERVAL
        return get_json(endpoint, params=params)

    def probe(fund_key):
        payload = paced_get({"investats_id": fund_key, "limit": 1, "offset": 0, "sort": "-date"})
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
            raise ValueError("ساختار پاسخ پرتفوی معتبر نیست.")
        rows = payload["data"]
        if len(rows) > 1:
            raise ValueError("API با وجود limit=1 بیش از یک ردیف برگرداند.")
        if not rows:
            return fund_key, None
        row = rows[0]
        if str(row.get("investats_id")) != str(fund_key):
            raise ValueError(f"شناسه پاسخ ({row.get('investats_id')!r}) با شناسه درخواستی یکسان نیست.")
        if not row.get("date"):
            raise ValueError("تاریخ گزارش پرتفوی وجود ندارد.")
        return fund_key, row["date"]

    latest, errors = {}, []
    with ThreadPoolExecutor(max_workers=min(SNAPSHOT_MAX_WORKERS, len(ids))) as pool:
        futures = {pool.submit(probe, key): key for key in ids}
        for future in as_completed(futures):
            key = futures[future]
            try:
                fund_key, day = future.result()
                if day:
                    latest[fund_key] = day
            except Exception as exc:
                errors.append(f"{key}: {str(exc)[:220]}")

    def fetch_holdings(fund_key, day):
        rows_all, offset, page_count = [], 0, 0
        while True:
            payload = paced_get({
                "investats_id": fund_key, "start_date": day, "end_date": day,
                "limit": page_size, "offset": offset, "sort": "-date",
            })
            if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                raise ValueError("ساختار پاسخ اقلام پرتفوی معتبر نیست.")
            rows = payload["data"]
            for row in rows:
                if str(row.get("investats_id")) != str(fund_key):
                    raise ValueError(f"شناسه پاسخ ({row.get('investats_id')!r}) با شناسه درخواستی یکسان نیست.")
                if row.get("date") != day:
                    raise ValueError("API فیلتر تاریخ آخرین گزارش را رعایت نکرد.")
            rows_all.extend(rows)
            page_count += 1
            meta = payload.get("meta") or {}
            if not meta.get("has_more"):
                break
            next_offset = meta.get("next_offset")
            if not isinstance(next_offset, int) or next_offset <= offset:
                raise ValueError("صفحه‌بندی اقلام پرتفوی معتبر نیست.")
            offset = next_offset
        return fund_key, day, rows_all, page_count

    successful, received, pages = {}, 0, 0
    with ThreadPoolExecutor(max_workers=min(SNAPSHOT_MAX_WORKERS, max(1, len(latest)))) as pool:
        futures = {pool.submit(fetch_holdings, key, day): key for key, day in latest.items()}
        for future in as_completed(futures):
            key = futures[future]
            try:
                fund_key, day, rows, page_count = future.result()
                successful[fund_key] = (day, rows)
                received += len(rows)
                pages += page_count
            except Exception as exc:
                errors.append(f"{key}: {str(exc)[:220]}")

    saved = unmatched = 0
    with connect() as db:
        for fund_key, (day, rows) in successful.items():
            fund = db.execute("SELECT id FROM funds WHERE investats_id=?", (fund_key,)).fetchone()
            if not fund:
                unmatched += 1
                continue
            fund_id = fund[0]
            saved_for_fund = 0
            for row in rows:
                holding_key = _portfolio_holding_key(row)
                if not holding_key:
                    unmatched += 1
                    continue
                db.execute(
                    """INSERT INTO fund_portfolio (
                        fund_id, report_date, publish_date, holding_key, holding,
                        holding_symbol, holding_investats_id, holding_group,
                        previous_quantity, purchased_quantity, purchase_cost,
                        sold_quantity, sale_proceeds, quantity, market_price,
                        cost, market_value, weight
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(fund_id, report_date, holding_key) DO UPDATE SET
                        publish_date=excluded.publish_date, holding=excluded.holding,
                        holding_symbol=excluded.holding_symbol,
                        holding_investats_id=excluded.holding_investats_id,
                        holding_group=excluded.holding_group,
                        previous_quantity=excluded.previous_quantity,
                        purchased_quantity=excluded.purchased_quantity,
                        purchase_cost=excluded.purchase_cost,
                        sold_quantity=excluded.sold_quantity, sale_proceeds=excluded.sale_proceeds,
                        quantity=excluded.quantity, market_price=excluded.market_price,
                        cost=excluded.cost, market_value=excluded.market_value,
                        weight=excluded.weight""",
                    (fund_id, day, row.get("publish_date"), holding_key, row.get("holding"),
                     row.get("holding_symbol"), row.get("holding_investats_id"), row.get("holding_group"),
                     row.get("previous_quantity"), row.get("purchased_quantity"), row.get("purchase_cost"),
                     row.get("sold_quantity"), row.get("sale_proceeds"), row.get("quantity"),
                     row.get("market_price"), row.get("cost"), row.get("market_value"), row.get("weight")),
                )
                saved += 1
                saved_for_fund += 1
            if saved_for_fund:
                db.execute("DELETE FROM fund_portfolio WHERE fund_id=? AND report_date < ?", (fund_id, day))
        status = "partial" if errors else "success"
        db.execute(
            "UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP, status=?, rows_received=?, error_message=? WHERE id=?",
            (status, received, "\n".join(errors)[:1000] or None, sync_id),
        )
    return {"endpoint": endpoint, "status": status, "funds_with_latest_date": len(latest),
            "funds_saved": len(successful), "rows": received, "saved": saved,
            "pages": pages, "unmatched": unmatched, "failed_funds": len(errors), "errors": errors[:10]}


def sync_fund_portfolio_data(kind, start_date=None, end_date=None, page_size=100, max_pages=1, pause_seconds=0):
    """آخرین گزارش پرتفوی یا آخرین خلاصه گردش هر صندوق را ذخیره می‌کند."""
    from datetime import date

    if bool(start_date) != bool(end_date):
        raise ValueError("تاریخ شروع و پایان باید هر دو وارد شوند یا هر دو خالی باشند.")
    if start_date:
        date.fromisoformat(start_date)
        date.fromisoformat(end_date)
        if start_date > end_date:
            raise ValueError("تاریخ شروع نباید بعد از پایان باشد.")
    endpoints = {
        "portfolio": "/api/v2/funds/portfolio",
        "turnover": "/api/v2/funds/portfolio-turnover",
    }
    if kind not in endpoints:
        raise ValueError("نوع داده باید portfolio یا turnover باشد.")
    if not 1 <= page_size <= 5000:
        raise ValueError("اندازه صفحه نامعتبر است.")

    endpoint = endpoints[kind]
    snapshot_mode = not start_date
    if kind == "portfolio":
        if not snapshot_mode:
            raise ValueError("دریافت تاریخچه پرتفوی غیرفعال است؛ فقط آخرین گزارش مجاز است.")
        if not 1 <= page_size <= 5000:
            raise ValueError("اندازه صفحه نامعتبر است.")
        return _sync_latest_portfolio_snapshot(endpoint, page_size)


    # هر صندوق فقط یک ردیف آخر لازم دارد. درخواست‌ها به‌صورت موازی و
    # با سقف همزمانی کنترل‌شده اجرا می‌شوند تا صدها درخواست ترتیبی طول نکشد.
    if kind == "turnover":
        if not snapshot_mode:
            raise ValueError("دریافت تاریخچه گردش پرتفوی غیرفعال است؛ فقط آخرین گزارش مجاز است.")
        initialize()
        with connect() as db:
            ids = [r[0] for r in db.execute(
                "SELECT investats_id FROM funds ORDER BY investats_id"
            ).fetchall()]
            sync_id = db.execute(
                "INSERT INTO api_sync_log (endpoint, status) VALUES (?, 'running')",
                (endpoint,),
            ).lastrowid

        if not ids:
            error = "فهرست صندوق‌ها خالی است. ابتدا اطلاعات پایه را دریافت کنید."
            with connect() as db:
                db.execute(
                    "UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP, status='failed', error_message=? WHERE id=?",
                    (error, sync_id),
                )
            return {"endpoint": endpoint, "status": "failed", "error": error}

        pace_lock = threading.Lock()
        next_request_at = [0.0]

        def fetch_latest(fund_key):
            # نرخ درخواست را زیر سقف اعلام‌شده API نگه می‌داریم.
            with pace_lock:
                now = time.monotonic()
                wait = max(0.0, next_request_at[0] - now)
                if wait:
                    time.sleep(wait)
                next_request_at[0] = max(now, next_request_at[0]) + 0.12
            params = {"investats_id": fund_key, "limit": 1, "offset": 0, "sort": "-date"}
            return fund_key, get_json(endpoint, params=params)

        received = saved = unmatched = pages = 0
        errors = []
        try:
            # شش درخواست همزمان، برای سریع‌شدن دریافت بدون فشار بی‌رویه به API.
            with ThreadPoolExecutor(max_workers=6) as pool:
                futures = {pool.submit(fetch_latest, fund_key): fund_key for fund_key in ids}
                for future in as_completed(futures):
                    fund_key = futures[future]
                    pages += 1
                    try:
                        _, payload = future.result()
                        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                            raise ValueError("ساختار پاسخ گردش پرتفوی معتبر نیست.")
                        rows = payload["data"]
                        if len(rows) > 1:
                            raise ValueError(
                                "API با وجود limit=1 بیش از یک ردیف برگرداند؛ تاریخچه ذخیره نشد."
                            )
                        if not rows:
                            continue

                        row = rows[0]
                        key, day = row.get("investats_id"), row.get("date")
                        if key != fund_key or not day:
                            unmatched += 1
                            continue

                        with connect() as db:
                            fund = db.execute(
                                "SELECT id FROM funds WHERE investats_id=?", (fund_key,)
                            ).fetchone()
                            if not fund:
                                unmatched += 1
                                continue
                            db.execute(
                                """INSERT INTO fund_portfolio_turnover (
                                    fund_id, report_date, publish_date, purchases, sales,
                                    net_purchases, holdings, holdings_bought, holdings_sold,
                                    portfolio_value, turnover_pct, gross_turnover_pct
                                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                                ON CONFLICT(fund_id, report_date) DO UPDATE SET
                                    publish_date=excluded.publish_date, purchases=excluded.purchases,
                                    sales=excluded.sales, net_purchases=excluded.net_purchases,
                                    holdings=excluded.holdings, holdings_bought=excluded.holdings_bought,
                                    holdings_sold=excluded.holdings_sold, portfolio_value=excluded.portfolio_value,
                                    turnover_pct=excluded.turnover_pct, gross_turnover_pct=excluded.gross_turnover_pct""",
                                (fund[0], day, row.get("publish_date"), row.get("purchases"),
                                 row.get("sales"), row.get("net_purchases"), row.get("holdings"),
                                 row.get("holdings_bought"), row.get("holdings_sold"),
                                 row.get("portfolio_value"), row.get("turnover_pct"),
                                 row.get("gross_turnover_pct")),
                            )
                            db.execute(
                                "DELETE FROM fund_portfolio_turnover WHERE fund_id=? AND report_date < ?",
                                (fund[0], day),
                            )
                        received += 1
                        saved += 1
                    except Exception as exc:
                        errors.append(f"{fund_key}: {str(exc)[:180]}")

            status = "partial" if errors else "success"
            error_text = " | ".join(errors[:10]) if errors else None
            with connect() as db:
                db.execute(
                    """UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP,
                       status=?, rows_received=?, error_message=? WHERE id=?""",
                    (status, received, error_text, sync_id),
                )
            return {
                "endpoint": endpoint, "status": status, "rows": received,
                "saved": saved, "unmatched": unmatched, "pages": pages,
                "failed_funds": len(errors),
                "errors": errors[:10],
            }
        except Exception as exc:
            with connect() as db:
                db.execute(
                    """UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP,
                       status='failed', rows_received=?, error_message=? WHERE id=?""",
                    (received, str(exc)[:1000], sync_id),
                )
            return {
                "endpoint": endpoint, "status": "failed", "rows": received,
                "saved": saved, "unmatched": unmatched, "pages": pages,
                "error": str(exc),
            }

    # دریافت پرتفوی ترکیبی: هر صندوق چندین قلم دارایی دارد؛ endpoint بدون
    # بازه تاریخی فقط آخرین گزارش را می‌دهد و باید همه اقلام همان گزارش دریافت شوند.
    initialize()
    with connect() as db:
        if not snapshot_mode:
            previous = db.execute(
                """SELECT 1 FROM api_sync_coverage
                   WHERE endpoint=? AND start_date=? AND end_date=?""",
                (endpoint, start_date, end_date),
            ).fetchone()
            if previous:
                return {"endpoint": endpoint, "status": "skipped",
                        "reason": "این بازه قبلاً کامل دریافت شده است."}
        ids = [r[0] for r in db.execute(
            "SELECT investats_id FROM funds ORDER BY investats_id"
        ).fetchall()]
        sync_id = db.execute(
            "INSERT INTO api_sync_log (endpoint, status) VALUES (?, 'running')",
            (endpoint,),
        ).lastrowid
    if not ids:
        error = "فهرست صندوق‌ها خالی است. ابتدا اطلاعات پایه را دریافت کنید."
        with connect() as db:
            db.execute(
                "UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP, status='failed', error_message=? WHERE id=?",
                (error, sync_id),
            )
        return {"endpoint": endpoint, "status": "failed", "error": error}

    received = saved = unmatched = pages = 0
    incomplete = False
    latest_dates = {}
    try:
        for start in range(0, len(ids), 50):
            batch, offset = ids[start:start + 50], 0
            while True:
                params = {"investats_id": batch, "limit": page_size, "offset": offset, "sort": "-date"}
                if not snapshot_mode:
                    params.update({"start_date": start_date, "end_date": end_date})
                payload = get_json(endpoint, params=params)
                if pause_seconds > 0:
                    time.sleep(pause_seconds)
                if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                    raise ValueError("ساختار پاسخ پرتفوی معتبر نیست.")
                rows = payload["data"]
                with connect() as db:
                    for row in rows:
                        key, day = row.get("investats_id"), row.get("date")
                        fund = db.execute(
                            "SELECT id FROM funds WHERE investats_id=?", (key,)
                        ).fetchone()
                        if key not in batch or not fund or not day:
                            unmatched += 1
                            continue
                        latest_dates[fund[0]] = max(day, latest_dates.get(fund[0], day))
                        holding_key = _portfolio_holding_key(row)
                        if not holding_key:
                            unmatched += 1
                            continue
                        db.execute(
                            """INSERT INTO fund_portfolio (
                                fund_id, report_date, publish_date, holding_key, holding,
                                holding_symbol, holding_investats_id, holding_group,
                                previous_quantity, purchased_quantity, purchase_cost,
                                sold_quantity, sale_proceeds, quantity, market_price,
                                cost, market_value, weight
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            ON CONFLICT(fund_id, report_date, holding_key) DO UPDATE SET
                                publish_date=excluded.publish_date, holding=excluded.holding,
                                holding_symbol=excluded.holding_symbol,
                                holding_investats_id=excluded.holding_investats_id,
                                holding_group=excluded.holding_group,
                                previous_quantity=excluded.previous_quantity,
                                purchased_quantity=excluded.purchased_quantity,
                                purchase_cost=excluded.purchase_cost,
                                sold_quantity=excluded.sold_quantity, sale_proceeds=excluded.sale_proceeds,
                                quantity=excluded.quantity, market_price=excluded.market_price,
                                cost=excluded.cost, market_value=excluded.market_value,
                                weight=excluded.weight""",
                            (fund[0], day, row.get("publish_date"), holding_key, row.get("holding"),
                             row.get("holding_symbol"), row.get("holding_investats_id"),
                             row.get("holding_group"), row.get("previous_quantity"),
                             row.get("purchased_quantity"), row.get("purchase_cost"),
                             row.get("sold_quantity"), row.get("sale_proceeds"),
                             row.get("quantity"), row.get("market_price"), row.get("cost"),
                             row.get("market_value"), row.get("weight")),
                        )
                        saved += 1
                received += len(rows)
                pages += 1
                meta = payload.get("meta") or {}
                if not meta.get("has_more"):
                    break
                next_offset = meta.get("next_offset")
                if not isinstance(next_offset, int) or next_offset <= offset:
                    raise ValueError("مقدار next_offset در پاسخ معتبر نیست.")
                offset = next_offset

        status = "partial" if incomplete else "success"
        with connect() as db:
            if status == "success":
                if snapshot_mode:
                    for fund_id, latest_day in latest_dates.items():
                        db.execute(
                            "DELETE FROM fund_portfolio WHERE fund_id=? AND report_date < ?",
                            (fund_id, latest_day),
                        )
                else:
                    db.execute(
                        """INSERT OR IGNORE INTO api_sync_coverage
                           (endpoint, start_date, end_date) VALUES (?, ?, ?)""",
                        (endpoint, start_date, end_date),
                    )
            db.execute(
                "UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP, status=?, rows_received=? WHERE id=?",
                (status, received, sync_id),
            )
        return {"endpoint": endpoint, "status": status, "rows": received,
                "saved": saved, "unmatched": unmatched, "pages": pages}
    except Exception as exc:
        with connect() as db:
            db.execute(
                "UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP, status='failed', rows_received=?, error_message=? WHERE id=?",
                (received, str(exc)[:1000], sync_id),
            )
        return {"endpoint": endpoint, "status": "failed", "error": str(exc)}


# دریافت متادیتای کامل، بازدهی عمومی و تقویم معاملاتی
def sync_selected_data(kind, start_date=None, end_date=None, page_size=500, max_pages=1, pause_seconds=0):
    """دریافت یکی از داده‌های انتخاب‌شده و ذخیره آن در SQLite."""
    from datetime import date

    allowed = ("metadata", "returns", "returns_live", "trading_days")
    if kind not in allowed:
        raise ValueError("نوع داده نامعتبر است.")
    if not 1 <= page_size <= 5000:
        raise ValueError("اندازه صفحه نامعتبر است.")
    if kind == "trading_days" and (not start_date or not end_date):
        raise ValueError("تاریخ شروع و پایان برای تقویم معاملاتی اجباری است.")
    if bool(start_date) != bool(end_date):
        raise ValueError("تاریخ شروع و پایان باید هر دو وارد شوند یا هر دو خالی باشند.")
    if start_date:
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
    snapshot_mode = kind == "returns" and not start_date
    if kind == "returns" and not snapshot_mode:
        with connect() as db:
            previous = db.execute(
                """SELECT 1 FROM api_sync_coverage
                   WHERE endpoint=? AND start_date=? AND end_date=?""",
                (endpoint, start_date, end_date),
            ).fetchone()
        if previous:
            return {"endpoint": endpoint, "status": "skipped",
                    "reason": "این بازه قبلاً کامل دریافت شده است."}

    with connect() as db:
        sync_id = db.execute(
            "INSERT INTO api_sync_log (endpoint, status) VALUES (?, 'running')",
            (endpoint,),
        ).lastrowid

    received = saved = unmatched = pages = 0
    partial = False
    latest_dates = {}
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
            seen_batch = set()
            while True:
                params = {"limit": page_size, "offset": offset}
                if kind == "returns":
                    params["sort"] = "-date"
                if batch:
                    params["investats_id"] = batch
                if start_date:
                    params["start_date"] = start_date
                if end_date:
                    params["end_date"] = end_date

                payload = get_json(endpoint, params=params)
                if pause_seconds > 0:
                    time.sleep(pause_seconds)
                if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                    raise ValueError(f"ساختار پاسخ {endpoint} معتبر نیست.")
                rows = payload["data"]
                meta = payload.get("meta") or {}

                with connect() as db:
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
                            latest_dates[asset_id] = max(day, latest_dates.get(asset_id, day))
                            seen_batch.add(asset_id)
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
                            asset = db.execute(
                                "SELECT 1 FROM assets WHERE investats_id = ?", (asset_id,)
                            ).fetchone()
                            if not asset:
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
                if not has_more or (snapshot_mode and len(seen_batch) >= len(batch)):
                    break
                next_offset = meta.get("next_offset")
                if not isinstance(next_offset, int) or next_offset <= offset:
                    raise ValueError(f"مقدار next_offset در {endpoint} معتبر نیست.")
                offset = next_offset

        status = "partial" if partial else "success"
        with connect() as db:
            db.execute(
                """UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP,
                   status=?, rows_received=? WHERE id=?""",
                (status, received, sync_id),
            )
            if kind == "returns" and status == "success":
                if snapshot_mode:
                    for asset_id, latest_day in latest_dates.items():
                        db.execute("DELETE FROM asset_returns WHERE asset_id=? AND return_date < ?",
                                   (asset_id, latest_day))
                else:
                    db.execute(
                        """INSERT OR IGNORE INTO api_sync_coverage
                           (endpoint, start_date, end_date) VALUES (?, ?, ?)""",
                        (endpoint, start_date, end_date),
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


# دریافت حباب و جریان نقدینگی زنده
def sync_market_data(kind, start_date=None, end_date=None, page_size=500, max_pages=1, pause_seconds=0):
    """دریافت حباب یا آخرین تصویر جریان پول صندوق‌ها."""
    from datetime import date

    endpoints = {
        "price_bubble": "/api/v2/funds/price-bubble",
        "price_bubble_live": "/api/v2/funds/price-bubble/live",
        "gold_bubble": "/api/v2/funds/gold-bubble",
        "gold_bubble_live": "/api/v2/funds/gold-bubble/live",
        "silver_bubble": "/api/v2/funds/silver-bubble",
        "silver_bubble_live": "/api/v2/funds/silver-bubble/live",
        "cash_flow_live": "/api/v2/cash-flow/assets/live",
    }
    if kind not in endpoints:
        raise ValueError("نوع داده نامعتبر است.")
    if not 1 <= page_size <= 5000:
        raise ValueError("اندازه صفحه نامعتبر است.")
    historical = kind in ("price_bubble", "gold_bubble", "silver_bubble")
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
        if historical:
            previous = db.execute(
                """SELECT 1 FROM api_sync_coverage
                   WHERE endpoint=? AND start_date=? AND end_date=?""",
                (endpoint, start_date, end_date),
            ).fetchone()
            if previous:
                return {"endpoint": endpoint, "status": "skipped",
                        "reason": "این بازه قبلاً کامل دریافت شده است."}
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
            while True:
                params = {"investats_id": batch, "limit": page_size, "offset": offset}
                if historical:
                    params.update({"from": start_date, "to": end_date})
                payload = get_json(endpoint, params=params)
                # بین درخواست‌های متوالی مکث می‌کنیم تا فشار روی API کمتر شود.
                if pause_seconds > 0:
                    time.sleep(pause_seconds)
                if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
                    raise ValueError(f"ساختار پاسخ {endpoint} معتبر نیست.")
                rows = payload["data"]
                meta = payload.get("meta") or {}

                with connect() as db:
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
                            # در حالت زنده فقط آخرین حباب هر صندوق نگه داشته می‌شود.
                            if kind == "price_bubble_live":
                                db.execute(
                                    """DELETE FROM fund_price_bubbles
                                       WHERE fund_id = (
                                           SELECT id FROM funds WHERE investats_id=?
                                       ) AND bubble_date < ?""",
                                    (asset_id, day),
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
                            if kind.endswith("_live"):
                                db.execute(
                                    """DELETE FROM fund_metal_bubbles
                                       WHERE fund_id=(SELECT id FROM funds WHERE investats_id=?)
                                         AND metal_type=? AND bubble_date < ?""",
                                    (asset_id, metal, day),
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

        status = "partial" if partial else "success"
        with connect() as db:
            db.execute(
                """UPDATE api_sync_log SET finished_at=CURRENT_TIMESTAMP,
                   status=?, rows_received=? WHERE id=?""",
                (status, received, sync_id),
            )
            if historical and status == "success":
                db.execute(
                    """INSERT OR IGNORE INTO api_sync_coverage
                       (endpoint, start_date, end_date) VALUES (?, ?, ?)""",
                    (endpoint, start_date, end_date),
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
