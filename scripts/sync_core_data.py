"""دریافت مرحله‌ای داده‌های اصلی برای مقایسه صندوق‌ها."""

import argparse
import json
import subprocess
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="دریافت داده‌های اصلی صندوق‌ها")
    parser.add_argument("--start-date", required=True)
    parser.add_argument("--end-date", required=True)
    parser.add_argument("--page-size", type=int, default=500)
    parser.add_argument("--pause-seconds", type=float, default=15)
    args = parser.parse_args()

    kinds = [
        ("metadata", None, None),
        ("returns", args.start_date, args.end_date),
        ("returns_live", None, None),
        ("trading_days", args.start_date, args.end_date),
    ]

    for number, (kind, start, end) in enumerate(kinds, 1):
        command = [
            sys.executable, "scripts/sync_selected_data.py",
            "--kind", kind, "--page-size", str(args.page_size),
            "--max-pages", "1", "--pause-seconds", str(args.pause_seconds),
        ]
        if start:
            command += ["--start-date", start, "--end-date", end]

        print(f"\\nمرحله {number} از {len(kinds)}: {kind}", flush=True)
        result = subprocess.run(command, check=False)
        if result.returncode:
            raise SystemExit(result.returncode)

    print("\\nدریافت داده‌های اصلی پایان یافت.", flush=True)


if __name__ == "__main__":
    main()
