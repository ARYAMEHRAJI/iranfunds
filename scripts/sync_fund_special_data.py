"""دریافت محدود اطلاعات تخصصی صندوق‌ها."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from iranfunds.sync import sync_fund_special_data


def main():
    parser = argparse.ArgumentParser(description="همگام‌سازی اطلاعات تخصصی صندوق‌ها")
    parser.add_argument(
        "--kind",
        choices=[
            "price_bubble", "gold_bubble", "silver_bubble", "leverage",
            "leveraged_units", "issuance_capacity", "fixed_income_reserve",
            "metal_weights",
        ],
        required=True,
    )
    parser.add_argument("--start-date", help="تاریخ شروع به شکل YYYY-MM-DD")
    parser.add_argument("--end-date", help="تاریخ پایان به شکل YYYY-MM-DD")
    parser.add_argument("--page-size", type=int, default=100)
    parser.add_argument("--max-pages", type=int, default=1)
    args = parser.parse_args()

    if args.kind != "metal_weights" and (not args.start_date or not args.end_date):
        parser.error("برای این نوع داده، --start-date و --end-date اجباری است.")

    result = sync_fund_special_data(
        args.kind, args.start_date, args.end_date,
        args.page_size, args.max_pages,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result["status"] == "failed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
