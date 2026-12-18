"""نمایش آخرین وضعیت دریافت اطلاعات از هر مسیر."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from iranfunds.report import get_sync_status


STATUS_LABELS = {
    "success": "موفق",
    "partial": "ناقص",
    "failed": "ناموفق",
    "running": "در حال اجرا",
}


def main():
    try:
        rows = get_sync_status()
    except FileNotFoundError as error:
        print(error)
        raise SystemExit(1)

    print("آخرین وضعیت دریافت اطلاعات")
    print("-" * 36)

    if not rows:
        print("هنوز سابقه‌ای از دریافت اطلاعات ثبت نشده است.")
        return

    for row in rows:
        status = STATUS_LABELS.get(row["status"], row["status"])
        print(f"مسیر: {row['endpoint']}")
        print(f"وضعیت: {status}")
        print(f"شروع: {row['started_at'] or '-'}")
        print(f"پایان: {row['finished_at'] or '-'}")
        print(f"تعداد ردیف دریافتی: {row['rows_received']}")
        if row["error_message"]:
            print(f"خطا: {row['error_message']}")
        print("-" * 36)


if __name__ == "__main__":
    main()
