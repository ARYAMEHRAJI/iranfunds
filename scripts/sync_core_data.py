"""دریافت فقط داده‌های موردنیاز صندوق‌ها از Investats."""

import argparse
import subprocess
import sys


def run(command, title):
    print(f"\n{title}", flush=True)
    result = subprocess.run(command, check=False)
    if result.returncode:
        raise SystemExit(result.returncode)


def main():
    parser = argparse.ArgumentParser(description="دریافت داده‌های موردنیاز صندوق‌ها")
    parser.add_argument("--page-size", type=int, default=5000)
    parser.add_argument("--pause-seconds", type=float, default=0)
    args = parser.parse_args()

    # فقط اطلاعات پایه، بازدهی تاریخی و زنده دریافت می‌شوند.
    for kind, pages in (("metadata", 1), ("returns", 20), ("returns_live", 1)):
        run([
            sys.executable, "scripts/sync_selected_data.py",
            "--kind", kind, "--page-size", str(args.page_size),
            "--max-pages", str(pages),
            "--pause-seconds", str(args.pause_seconds),
        ], f"دریافت {kind}")

    # فقط آلفا و بتا و وزن کلاس‌های دارایی در فهرست نیازها هستند.
    for kind in ("alpha_beta", "asset_allocation"):
        run([
            sys.executable, "scripts/sync_fund_metrics.py",
            "--kind", kind, "--page-size", "5000",
            # بعضی endpointها بیش از ۱۰۰ هزار رکورد دارند.
            # سقف تابع همگام‌سازی ۱۰۰ صفحه است.
            "--max-pages", "100",
            "--pause-seconds", str(args.pause_seconds),
        ], f"دریافت {kind}")

    # آخرین AUM هر صندوق
    run([
        sys.executable, "scripts/sync_fund_history.py",
        "--kind", "aum", "--page-size", "5000",
        "--max-pages", "20",
        "--pause-seconds", str(args.pause_seconds),
    ], "دریافت آخرین AUM صندوق‌ها")

    # آخرین پرتفوی و گردش پرتفوی
    for kind in ("portfolio", "turnover"):
        run([
            sys.executable, "scripts/sync_portfolio.py",
            "--kind", kind, "--page-size", "5000",
            "--max-pages", "20",
            "--pause-seconds", str(args.pause_seconds),
        ], f"دریافت {kind}")

    # آخرین حباب صندوق‌های ETF، طلا و نقره
    for kind in ("price_bubble_live", "gold_bubble_live", "silver_bubble_live"):
        run([
            sys.executable, "scripts/sync_market_data.py",
            "--kind", kind, "--page-size", "5000",
            "--max-pages", "20",
            "--pause-seconds", str(args.pause_seconds),
        ], f"دریافت {kind}")

    # پروفایل وب‌سایت‌ها باید پیش از دریافت تاریخچه NAV ثبت شوند.
    run([
        sys.executable, "scripts/sync_fund_website_data.py",
        "--kind", "profiles", "--page-size", "5000", "--max-pages", "20",
    ], "دریافت پروفایل وب‌سایت صندوق‌ها")

    # تاریخچه روزانه NAV از ابتدای داده‌های قابل ارائه تا امروز
    from datetime import date
    today = date.today().isoformat()
    run([
        sys.executable, "scripts/sync_fund_website_data.py",
        "--kind", "nav", "--start-date", "2000-01-01",
        "--end-date", today, "--page-size", "5000", "--max-pages", "100",
    ], "دریافت تاریخچه روزانه NAV")

    # تقویم معاملاتی از ابتدای داده‌های اعلام‌شده در مستندات
    run([
        sys.executable, "scripts/sync_selected_data.py",
        "--kind", "trading_days", "--start-date", "2008-12-01",
        "--end-date", today, "--page-size", "5000", "--max-pages", "10",
    ], "دریافت تقویم روزهای معاملاتی")

    # آخرین ارزش معاملات روزانه هر صندوق و دارایی
    run([
        sys.executable, "scripts/sync_market_data.py",
        "--kind", "ohlcv_live", "--page-size", "5000",
        "--max-pages", "20", "--pause-seconds", str(args.pause_seconds),
    ], "دریافت آخرین ارزش معاملات")

    print("\nدریافت داده‌های درخواستی پایان یافت.", flush=True)


if __name__ == "__main__":
    main()
