"""دریافت فقط آخرین داده‌های موردنیاز صندوق‌ها از Investats."""

import argparse
import sqlite3
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path


def run(command, title, failures):
    """هر بخش مستقل اجرا شود تا خطای یک مسیر مانع مسیرهای بعدی نشود."""
    print(f"\n{title}", flush=True)
    result = subprocess.run(command, check=False)
    if result.returncode:
        failures.append(title)
        print(f"\nهشدار: {title} ناموفق بود. بخش‌های بعدی اجرا می‌شوند.", flush=True)


def compact_database():
    """فقط آخرین تصویر هر شاخص را نگه می‌دارد و تاریخچه‌های خارج از نیاز را پاک می‌کند."""
    path = Path("data/iranfunds.db")
    if not path.exists():
        raise SystemExit("فایل دیتابیس برای پاک‌سازی پیدا نشد.")

    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys = ON")

    # این داده‌ها دیگر جزو نیاز پروژه نیستند و هیچ درخواست تازه‌ای هم برایشان نمی‌رود.
    for table in (
        "fund_nav", "fund_website_profiles", "asset_returns",
        "trading_days", "asset_cash_flows", "fund_portfolio",
    ):
        db.execute(f"DELETE FROM {table}")

    # حذف نسخه‌های قدیمی از داده‌هایی که فقط آخرین گزارششان لازم است.
    statements = (
        """DELETE FROM fund_aum
           WHERE report_date < (SELECT MAX(x.report_date) FROM fund_aum x
                                WHERE x.fund_id=fund_aum.fund_id)""",
        """DELETE FROM fund_risk_metrics
           WHERE metric_date < (SELECT MAX(x.metric_date) FROM fund_risk_metrics x
                                WHERE x.fund_id=fund_risk_metrics.fund_id
                                  AND x.benchmark_type=fund_risk_metrics.benchmark_type)""",
        """DELETE FROM fund_asset_allocations
           WHERE report_date < (SELECT MAX(x.report_date) FROM fund_asset_allocations x
                                WHERE x.fund_id=fund_asset_allocations.fund_id)""",
        """DELETE FROM fund_portfolio_turnover
           WHERE report_date < (SELECT MAX(x.report_date) FROM fund_portfolio_turnover x
                                WHERE x.fund_id=fund_portfolio_turnover.fund_id)""",
        """DELETE FROM fund_price_bubbles
           WHERE bubble_date < (SELECT MAX(x.bubble_date) FROM fund_price_bubbles x
                                WHERE x.fund_id=fund_price_bubbles.fund_id)""",
        """DELETE FROM fund_metal_bubbles
           WHERE bubble_date < (SELECT MAX(x.bubble_date) FROM fund_metal_bubbles x
                                WHERE x.fund_id=fund_metal_bubbles.fund_id
                                  AND x.metal_type=fund_metal_bubbles.metal_type)""",
        """DELETE FROM asset_ohlcv
           WHERE candle_date < date('now', '-30 days')""",
    )
    for statement in statements:
        db.execute(statement)

    # پاسخ خام API تکرار داده‌های اصلی بود و دیگر ذخیره نمی‌شود.
    db.execute("DROP TABLE IF EXISTS api_raw_data")
    db.commit()

    counts = {}
    for table in (
        "funds", "fund_categories", "fund_metadata", "fund_aum",
        "fund_risk_metrics", "fund_asset_allocations",
        "fund_portfolio_turnover", "fund_price_bubbles",
        "fund_metal_bubbles", "asset_returns_live", "asset_ohlcv",
    ):
        counts[table] = db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    db.close()

    # بازگرداندن فضای آزادشده به فایل واقعی دیتابیس.
    db = sqlite3.connect(path)
    db.execute("VACUUM")
    db.close()
    print("\nتعداد رکوردهای باقی‌مانده پس از پاک‌سازی:", counts, flush=True)
    print(f"حجم دیتابیس پس از فشرده‌سازی: {path.stat().st_size / (1024 * 1024):.1f} MB", flush=True)


def main():
    parser = argparse.ArgumentParser(description="دریافت آخرین داده‌های موردنیاز صندوق‌ها")
    parser.add_argument("--page-size", type=int, default=5000)
    parser.add_argument("--pause-seconds", type=float, default=0)
    args = parser.parse_args()
    failures = []

    for kind in ("metadata", "returns_live"):
        run([
            sys.executable, "scripts/sync_selected_data.py",
            "--kind", kind, "--page-size", str(args.page_size),
            "--pause-seconds", str(args.pause_seconds),
        ], f"دریافت {kind}", failures)

    for kind in ("alpha_beta", "asset_allocation"):
        run([
            sys.executable, "scripts/sync_fund_metrics.py",
            "--kind", kind, "--page-size", "5000",
            "--pause-seconds", str(args.pause_seconds),
        ], f"دریافت {kind}", failures)

    run([
        sys.executable, "scripts/sync_fund_history.py",
        "--kind", "aum", "--page-size", "5000",
        "--pause-seconds", str(args.pause_seconds),
    ], "دریافت آخرین AUM صندوق‌ها", failures)

    run([
        sys.executable, "scripts/sync_portfolio.py",
        "--kind", "turnover", "--page-size", "5000",
        "--pause-seconds", str(args.pause_seconds),
    ], "دریافت آخرین گردش پرتفوی صندوق‌ها", failures)

    for kind in ("price_bubble_live", "gold_bubble_live", "silver_bubble_live"):
        run([
            sys.executable, "scripts/sync_market_data.py",
            "--kind", kind, "--page-size", "5000",
            "--pause-seconds", str(args.pause_seconds),
        ], f"دریافت آخرین حباب {kind}", failures)

    # ارزش معاملات فقط برای یک ماه اخیر دریافت می‌شود.
    today = date.today()
    month_ago = today - timedelta(days=30)
    run([
        sys.executable, "scripts/sync_market_data.py",
        "--kind", "ohlcv", "--start-date", month_ago.isoformat(),
        "--end-date", today.isoformat(), "--page-size", "5000",
        "--pause-seconds", str(args.pause_seconds),
    ], "دریافت ارزش معاملات یک ماه اخیر (در صورت دسترسی API)", failures)

    compact_database()

    if failures:
        print("\nبخش‌های ناموفق و قابل تلاش مجدد:", flush=True)
        for item in failures:
            print(f"- {item}", flush=True)
    else:
        print("\nهمه بخش‌ها بدون خطای ثبت‌شده پایان یافتند.", flush=True)


if __name__ == "__main__":
    main()
