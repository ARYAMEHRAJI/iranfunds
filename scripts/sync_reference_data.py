"""Run a bounded reference-data sync from the repository root."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from iranfunds.sync import sync_reference_data


def main():
    parser = argparse.ArgumentParser(description="Sync Investats reference data to SQLite.")
    parser.add_argument("--page-size", type=int, default=100)
    parser.add_argument("--max-pages", type=int, default=1)
    parser.add_argument("--pause-seconds", type=float, default=0)
    parser.add_argument(
        "--asset-type",
        action="append",
        dest="asset_types",
        help="Limit asset directory to a type. Repeat to include multiple types.",
    )
    args = parser.parse_args()
    result = sync_reference_data(
        page_size=args.page_size,
        max_pages=args.max_pages,
        asset_types=args.asset_types,
        pause_seconds=args.pause_seconds,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if any(item["status"] != "success" for item in result):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
