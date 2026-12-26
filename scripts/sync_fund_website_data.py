"""دریافت محدود فهرست پوشش و تاریخچه NAV وب‌سایت صندوق‌ها."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from iranfunds.sync import sync_fund_website_nav, sync_fund_website_profiles


def main():
    parser = argparse.ArgumentParser(description="همگام‌سازی NAV وب‌سایت صندوق‌ها")
    parser.add_argument("--kind", choices=["profiles", "nav"], required=True)
    parser.add_argument("--start-date", help="تاریخ شروع NAV به شکل YYYY-MM-DD")
    parser.add_argument("--end-date", help="تاریخ پایان NAV به شکل YYYY-MM-DD")
    parser.add_argument("--page-size", type=int, default=100)
    parser.add_argument("--max-pages", type=int, default=1)
    args = parser.parse_args()

    if args.kind == "profiles":
        result = sync_fund_website_profiles(args.page_size, args.max_pages)
    else:
        if not args.start_date or not args.end_date:
            parser.error("برای دریافت NAV، تاریخ شروع و پایان الزامی است.")
        result = sync_fund_website_nav(
            args.start_date, args.end_date, args.page_size, args.max_pages
        )

    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result["status"] in ("failed", "partial"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
