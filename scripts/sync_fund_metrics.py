"""دریافت آلفا، بتا و ترکیب دارایی صندوق‌ها."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from iranfunds.sync import sync_fund_metrics


def main():
    parser = argparse.ArgumentParser(description="دریافت شاخص‌های تحلیلی صندوق‌ها")
    parser.add_argument(
        "--kind",
        choices=["alpha_beta", "sector_beta", "asset_allocation"],
        required=True,
    )
    parser.add_argument("--start-date", required=True)
    parser.add_argument("--end-date", required=True)
    parser.add_argument("--page-size", type=int, default=500)
    parser.add_argument("--max-pages", type=int, default=1)
    parser.add_argument("--pause-seconds", type=float, default=15)
    args = parser.parse_args()

    result = sync_fund_metrics(
        args.kind, args.start_date, args.end_date,
        args.page_size, args.max_pages, args.pause_seconds,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result["status"] in ("failed", "partial"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
