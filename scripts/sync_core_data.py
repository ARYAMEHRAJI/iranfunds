"""دریافت مرحله‌ای داده‌های اصلی برای مقایسه صندوق‌ها."""

import argparse
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description="دریافت داده‌های اصلی صندوق‌ها")
    parser.add_argument("--start-date", required=True)
    parser.add_argument("--end-date", required=True)
    parser.add_argument("--page-size", type=int, default=500)
    parser.add_argument("--pause-seconds", type=float, default=15)
    args = parser.parse_args()

    # تقویم معاملاتی فعلاً از دسترس کلید فعلی خارج است.
    # برای بازدهی سه صفحه از هر گروه صندوق دریافت می‌کنیم.
    kinds = [
        ("metadata", None, None, 1),
        ("returns", args.start_date, args.end_date, 3),
        ("returns_live", None, None, 1),
    ]
    metrics = ["alpha_beta", "sector_beta", "asset_allocation"]

    for number, (kind, start, end, max_pages) in enumerate(kinds, 1):
        command = [
            sys.executable, "scripts/sync_selected_data.py",
            "--kind", kind, "--page-size", str(args.page_size),
            "--max-pages", str(max_pages),
            "--pause-seconds", str(args.pause_seconds),
        ]
        if start:
            command += ["--start-date", start, "--end-date", end]

        print(f"\nمرحله {number} از {len(kinds)}: {kind}", flush=True)
        result = subprocess.run(command, check=False)
        if result.returncode:
            raise SystemExit(result.returncode)

    # دریافت آلفا، بتا و ترکیب دارایی با یک درخواست محدود برای هر بخش
    metrics_failed = False
    for kind in metrics:
        command = [
            sys.executable, "scripts/sync_fund_metrics.py",
            "--kind", kind,
            "--start-date", args.start_date,
            "--end-date", args.end_date,
            "--page-size", "5000",
            "--max-pages", "10",
            "--pause-seconds", str(args.pause_seconds),
        ]
        print(f"\nدریافت شاخص تحلیلی: {kind}", flush=True)
        result = subprocess.run(command, check=False)
        if result.returncode:
            metrics_failed = True

    # دریافت تاریخچه ارزش خالص دارایی صندوق‌ها
    command = [
        sys.executable, "scripts/sync_fund_history.py",
        "--kind", "aum",
        "--start-date", args.start_date,
        "--end-date", args.end_date,
        "--page-size", "5000",
        "--max-pages", "10",
        "--pause-seconds", str(args.pause_seconds),
    ]
    print("\nدریافت آخرین ارزش دارایی صندوق‌ها", flush=True)
    aum_result = subprocess.run(command, check=False)

    # دریافت کامل پرتفوی صندوق‌ها
    portfolio_command = [
        sys.executable, "scripts/sync_portfolio.py",
        "--kind", "portfolio",
        "--start-date", args.start_date,
        "--end-date", args.end_date,
        "--page-size", str(args.page_size),
        "--max-pages", "10",
        "--pause-seconds", "1",
    ]
    print("\nدریافت پرتفوی صندوق‌ها", flush=True)
    portfolio_result = subprocess.run(portfolio_command, check=False)

    # دریافت آخرین حباب قیمت صندوق‌ها
    bubble_command = [
        sys.executable, "scripts/sync_market_data.py",
        "--kind", "price_bubble_live",
        "--page-size", str(args.page_size),
        "--max-pages", "1",
        "--pause-seconds", str(args.pause_seconds),
    ]
    print("\nدریافت آخرین حباب صندوق‌ها", flush=True)
    bubble_result = subprocess.run(bubble_command, check=False)

    if metrics_failed or aum_result.returncode or portfolio_result.returncode or bubble_result.returncode:
        raise SystemExit(1)

    print("\nدریافت داده‌های اصلی پایان یافت.", flush=True)


if __name__ == "__main__":
    main()
