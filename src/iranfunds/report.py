"""گزارش تعداد رکوردهای ذخیره‌شده در دیتابیس محلی."""

import sqlite3
from pathlib import Path

TABLES = [
    "assets", "fund_categories", "funds", "fund_metadata",
    "fund_website_profiles", "fund_nav", "fund_aum", "fund_risk_metrics",
    "fund_asset_allocations", "fund_portfolio", "fund_portfolio_turnover",
    "asset_cash_flows", "fund_price_bubbles", "fund_metal_bubbles",
    "trading_days", "api_raw_data", "api_sync_log", "api_sync_coverage",
    "asset_returns", "asset_returns_live", "asset_ohlcv",
    "asset_cash_flows_live",
]


def get_table_counts(db_path="data/iranfunds.db"):
    """تعداد رکوردهای جدول‌ها را بدون تغییر دیتابیس برمی‌گرداند."""
    path = Path(db_path)
    if not path.is_file():
        raise FileNotFoundError("دیتابیس پیدا نشد. ابتدا دیتابیس را بسازید.")

    with sqlite3.connect(path) as db:
        existing = {
            row[0] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        counts = {}
        for table in TABLES:
            if table in existing:
                counts[table] = db.execute(
                    f'SELECT COUNT(*) FROM "{table}"'
                ).fetchone()[0]
            else:
                counts[table] = None
    return counts


def get_sync_status(db_path="data/iranfunds.db"):
    """آخرین وضعیت هر مسیر دریافت را فقط از دیتابیس می‌خواند."""
    path = Path(db_path)
    if not path.is_file():
        raise FileNotFoundError("دیتابیس پیدا نشد. ابتدا دیتابیس را بسازید.")

    with sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True) as db:
        exists = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='api_sync_log'"
        ).fetchone()
        if not exists:
            return []

        rows = db.execute(
            """SELECT endpoint, started_at, finished_at, status,
                      rows_received, error_message
               FROM api_sync_log
               ORDER BY started_at DESC, id DESC"""
        ).fetchall()

    latest = {}
    for endpoint, started, finished, status, rows, error in rows:
        if endpoint not in latest:
            latest[endpoint] = {
                "endpoint": endpoint,
                "started_at": started,
                "finished_at": finished,
                "status": status,
                "rows_received": rows,
                "error_message": error,
            }
    return list(latest.values())


def check_database(db_path="data/iranfunds.db"):
    """سلامت SQLite و ارتباط کلیدهای خارجی را بدون تغییر بررسی می‌کند."""
    path = Path(db_path)
    if not path.is_file():
        raise FileNotFoundError("دیتابیس پیدا نشد. ابتدا دیتابیس را بسازید.")

    with sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True) as db:
        integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
        foreign_keys = db.execute("PRAGMA foreign_key_check").fetchall()

    return {
        "integrity": integrity,
        "foreign_key_errors": foreign_keys,
        "is_healthy": integrity == "ok" and not foreign_keys,
    }


def check_data_quality(db_path="data/iranfunds.db"):
    """فیلدهای خالی، کلیدهای تکراری و ارتباط‌های خراب را بررسی می‌کند."""
    path = Path(db_path)
    if not path.is_file():
        raise FileNotFoundError("دیتابیس پیدا نشد. ابتدا دیتابیس را بسازید.")

    required_text = {
        "funds": ["investats_id", "name"],
        "assets": ["investats_id", "name"],
        "fund_categories": ["name"],
    }
    duplicate_keys = {
        "funds": ["investats_id"],
        "assets": ["investats_id"],
        "fund_nav": ["profile_id", "nav_date"],
        "asset_returns": ["asset_id", "return_date"],
        "fund_portfolio": ["fund_id", "report_date", "holding_key"],
    }

    with sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True) as db:
        tables = {
            row[0] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        empty_fields = []
        duplicates = []

        for table, columns in required_text.items():
            if table not in tables:
                continue
            available = {
                row[1] for row in db.execute(f'PRAGMA table_info("{table}")')
            }
            for column in columns:
                if column not in available:
                    continue
                count = db.execute(
                    f'''SELECT COUNT(*) FROM "{table}"
                        WHERE "{column}" IS NULL OR TRIM("{column}") = '' '''
                ).fetchone()[0]
                if count:
                    empty_fields.append({
                        "table": table, "column": column, "count": count
                    })

        for table, columns in duplicate_keys.items():
            if table not in tables:
                continue
            available = {
                row[1] for row in db.execute(f'PRAGMA table_info("{table}")')
            }
            if not all(column in available for column in columns):
                continue
            keys = ", ".join(f'"{column}"' for column in columns)
            count = db.execute(
                f'''SELECT COUNT(*) FROM (
                        SELECT 1 FROM "{table}"
                        GROUP BY {keys} HAVING COUNT(*) > 1
                    )'''
            ).fetchone()[0]
            if count:
                duplicates.append({
                    "table": table, "columns": columns, "count": count
                })

        foreign_keys = db.execute("PRAGMA foreign_key_check").fetchall()

    return {
        "empty_fields": empty_fields,
        "duplicates": duplicates,
        "foreign_key_errors": foreign_keys,
        "is_clean": not empty_fields and not duplicates and not foreign_keys,
    }


DATA_COVERAGE = {
    "تاریخچه روزانه NAV": ["fund_nav"],
    "مشخصات صندوق‌ها": ["funds"],
    "مشخصات دسته‌بندی صندوق‌ها": ["fund_categories"],
    "بازدهی تاریخی و زنده": ["asset_returns", "asset_returns_live"],
    "آلفا و بتا": ["fund_risk_metrics"],
    "ارزش دارایی صندوق‌ها": ["fund_aum"],
    "وزن کلاس‌های دارایی": ["fund_asset_allocations"],
    "پرتفوی صندوق‌ها": ["fund_portfolio"],
    "مشخصات صندوق‌های قابل معامله": ["fund_metadata"],
    "روزهای معاملاتی": ["trading_days"],
    "حباب صندوق‌ها، طلا و نقره": ["fund_price_bubbles", "fund_metal_bubbles"],
    "گردش پرتفوی": ["fund_portfolio_turnover"],
    "جریان نقدینگی تاریخی و زنده": ["asset_cash_flows", "asset_cash_flows_live"],
    "ارزش معاملات": ["asset_ohlcv"],
}


def get_data_coverage(db_path="data/iranfunds.db"):
    """وجود جدول‌ها و تعداد رکوردهای بخش‌های اصلی پروژه را گزارش می‌کند."""
    path = Path(db_path)
    if not path.is_file():
        raise FileNotFoundError("دیتابیس پیدا نشد. ابتدا دیتابیس را بسازید.")

    with sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True) as db:
        existing = {
            row[0] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        report = []
        for label, tables in DATA_COVERAGE.items():
            counts = {
                table: (
                    db.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                    if table in existing else None
                )
                for table in tables
            }
            available = all(value is not None for value in counts.values())
            filled = [value for value in counts.values() if value is not None and value > 0]
            if not available:
                status = "missing_table"
            elif not filled:
                status = "empty"
            elif len(filled) < len(counts):
                status = "partial"
            else:
                status = "complete"

            report.append({
                "section": label,
                "tables": counts,
                "is_available": available,
                "has_data": bool(filled),
                "status": status,
            })
    return report
