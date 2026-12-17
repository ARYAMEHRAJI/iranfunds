"""برآورد تعداد درخواست‌ها، بدون اتصال به API."""
from math import ceil
from pathlib import Path
import sqlite3


def estimate_requests(fund_count, matched_fund_count, max_pages=1):
    """حداکثر درخواست‌های یک دور دریافت همه انواع داده را تخمین می‌زند."""
    if fund_count < 0 or matched_fund_count < 0 or max_pages < 1:
        raise ValueError("تعدادها نامعتبر هستند.")

    fund_batches = ceil(fund_count / 50)
    matched_batches = ceil(matched_fund_count / 50)

    items = {
        "اطلاعات پایه": (2 + fund_batches) * max_pages,
        "پروفایل و NAV وب‌سایت": 2 * max_pages,
        "AUM": max_pages,
        "متادیتا، بازدهی و بازدهی زنده": 3 * fund_batches * max_pages,
        "تقویم معاملاتی": max_pages,
        "آلفا، بتا و وزن دارایی": 3 * max_pages,
        "پرتفوی و گردش پرتفوی": 2 * fund_batches * max_pages,
        "جریان نقدینگی": matched_batches * max_pages,
        "حباب، OHLCV و داده‌های زنده بازار": 9 * max_pages,
    }
    return items, sum(items.values())


def read_fund_counts(db_path="data/iranfunds.db"):
    """تعداد صندوق‌ها را از دیتابیس محلی می‌خواند، بدون ساخت دیتابیس."""
    path = Path(db_path)
    if not path.exists():
        return 0, 0

    try:
        with sqlite3.connect(path) as db:
            funds = db.execute("SELECT COUNT(*) FROM funds").fetchone()[0]
            matched = db.execute(
                """SELECT COUNT(*) FROM funds f
                   JOIN assets a ON a.investats_id = f.investats_id"""
            ).fetchone()[0]
        return funds, matched
    except sqlite3.Error:
        return 0, 0
