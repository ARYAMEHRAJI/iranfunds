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
