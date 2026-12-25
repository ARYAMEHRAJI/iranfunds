"""دریافت حباب، ارزش معاملات و جریان نقدینگی زنده."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from iranfunds.sync import sync_market_data


def main():
    parser = argparse.ArgumentParser(description="همگام‌سازی داده‌های بازار صندوق‌ها")
    parser.add_argument("--kind", choices=[
        "price_bubble", "price_bubble_live", "gold_bubble", "gold_bubble_live",
        "silver_bubble", "silver_bubble_live", "ohlcv", "ohlcv_live", "cash_flow_live"
    ], required=True)
    parser.add_argument("--start-date")
    parser.add_argument("--end-date")
    parser.add_argument("--page-size", type=int, default=500)
    parser.add_argument("--max-pages", type=int, default=1)
    parser.add_argument("--pause-seconds", type=float, default=0)
    args = parser.parse_args()
    result = sync_market_data(args.kind, args.start_date, args.end_date,
                              args.page_size, args.max_pages, args.pause_seconds)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result["status"] in ("failed", "partial"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
