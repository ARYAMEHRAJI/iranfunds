"""اجرای مرحله‌ای همه دریافت‌های انتخاب‌شده."""

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from iranfunds.batch import build_sync_commands, validate_sync_dates


def main():
    parser = argparse.ArgumentParser(description="برنامه‌ریزی دریافت همه داده‌های انتخاب‌شده")
    parser.add_argument("--start-date", required=True, help="تاریخ شروع YYYY-MM-DD")
    parser.add_argument("--end-date", required=True, help="تاریخ پایان YYYY-MM-DD")
    parser.add_argument("--page-size", type=int, default=100)
    parser.add_argument("--execute", action="store_true",
                        help="اجرای واقعی درخواست‌ها به Investats")
    args = parser.parse_args()

    if args.page_size < 1 or args.page_size > 5000:
        parser.error("page-size باید بین ۱ تا ۵۰۰۰ باشد.")
    try:
        validate_sync_dates(args.start_date, args.end_date)
    except ValueError as error:
        parser.error(str(error))

    commands = build_sync_commands(args.start_date, args.end_date, args.page_size)
    print("تعداد مراحل:", len(commands))
    print("حالت:", "اجرای واقعی" if args.execute else "فقط نمایش برنامه")
    for number, command in enumerate(commands, start=1):
        print(f"{number:02d}. python " + " ".join(command))

    if not args.execute:
        print("\nبرای اجرای واقعی، گزینه --execute را اضافه کنید.")
        return

    for number, command in enumerate(commands, start=1):
        print(f"\nمرحله {number} از {len(commands)}")
        result = subprocess.run([sys.executable, *command], cwd=ROOT)
        if result.returncode != 0:
            print("اجرا متوقف شد. مرحله ناموفق را بررسی کنید.")
            raise SystemExit(result.returncode)

    print("\nهمه مراحل با موفقیت پایان یافتند.")


if __name__ == "__main__":
    main()
