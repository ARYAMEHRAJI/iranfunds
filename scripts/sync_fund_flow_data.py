"""دریافت جریان نقدینگی حقیقی صندوق‌ها."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from iranfunds.sync import sync_fund_flow_data


def main():
    parser = argparse.ArgumentParser(description="همگام‌سازی جریان نقدینگی صندوق‌ها")
    parser.add_argument("--start-date", required=True, help="تاریخ شروع به شکل YYYY-MM-DD")
    parser.add_argument("--end-date", required=True, help="تاریخ پایان به شکل YYYY-MM-DD")
    parser.add_argument("--page-size", type=int, default=100)
    parser.add_argument("--max-pages", type=int, default=1)
    args = parser.parse_args()
    result = sync_fund_flow_data("cash_flow", args.start_date, args.end_date,
                                 args.page_size, args.max_pages)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result["status"] in ("failed", "partial"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
