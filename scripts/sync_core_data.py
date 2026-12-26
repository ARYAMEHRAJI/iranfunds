"""دریافت فقط داده‌های موردنیاز صندوق‌ها از Investats."""

import argparse
import subprocess
import sys


def run(command, title, failures):
    """هر بخش مستقل اجرا شود و خطای آن مانع دریافت بخش‌های بعدی نشود."""
    print(f"\n{title}", flush=True)
    result = subprocess.run(command, check=False)
    if result.returncode:
        failures.append(title)
        print(f"\nهشدار: {title} ناموفق بود. از آن عبور می‌کنیم و بخش بعدی را اجرا می‌کنیم.", flush=True)


def main():
    parser = argparse.ArgumentParser(description="دریافت داده‌های موردنیاز صندوق‌ها")
    parser.add_argument("--page-size", type=int, default=5000)
    parser.add_argument("--pause-seconds", type=float, default=0)
    args = parser.parse_args()
    failures = []

    # هر نوع داده مستقل است. خطای یک نوع، دریافت بقیه را متوقف نمی‌کند.
    for kind in ("metadata", "returns", "returns_live"):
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

    for kind in ("portfolio", "turnover"):
        run([
            sys.executable, "scripts/sync_portfolio.py",
            "--kind", kind, "--page-size", "5000",
            "--pause-seconds", str(args.pause_seconds),
        ], f"دریافت {kind}", failures)

    for kind in ("price_bubble_live", "gold_bubble_live", "silver_bubble_live"):
        run([
            sys.executable, "scripts/sync_market_data.py",
            "--kind", kind, "--page-size", "5000",
            "--pause-seconds", str(args.pause_seconds),
        ], f"دریافت {kind}", failures)

    # پروفایل‌ها پیش از تاریخچه NAV دریافت می‌شوند.
    run([
        sys.executable, "scripts/sync_fund_website_data.py",
        "--kind", "profiles", "--page-size", "5000",
    ], "دریافت پروفایل وب‌سایت صندوق‌ها", failures)

    from datetime import date
    today = date.today().isoformat()
    run([
        sys.executable, "scripts/sync_fund_website_data.py",
        "--kind", "nav", "--start-date", "2000-01-01",
        "--end-date", today, "--page-size", "5000",
    ], "دریافت تاریخچه روزانه NAV", failures)

    run([
        sys.executable, "scripts/sync_selected_data.py",
        "--kind", "trading_days", "--start-date", "2008-12-01",
        "--end-date", today, "--page-size", "5000",
    ], "دریافت تقویم روزهای معاملاتی", failures)

    run([
        sys.executable, "scripts/sync_market_data.py",
        "--kind", "ohlcv_live", "--page-size", "5000",
        "--pause-seconds", str(args.pause_seconds),
    ], "دریافت آخرین ارزش معاملات", failures)

    print("\nدریافت سایر بخش‌ها ادامه یافت.", flush=True)
    if failures:
        print("\nبخش‌های ناموفق و قابل تلاش مجدد:", flush=True)
        for item in failures:
            print(f"- {item}", flush=True)
    else:
        print("\nهمه بخش‌ها بدون خطای ثبت‌شده پایان یافتند.", flush=True)


if __name__ == "__main__":
    main()
