"""بررسی سلامت فایل دیتابیس محلی."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from iranfunds.report import check_database


def main():
    try:
        result = check_database()
    except FileNotFoundError as error:
        print(error)
        raise SystemExit(1)

    print(f"بررسی ساختار دیتابیس: {result['integrity']}")
    if result["foreign_key_errors"]:
        print(f"تعداد خطاهای ارتباط جدول‌ها: {len(result['foreign_key_errors'])}")
        for error in result["foreign_key_errors"]:
            print(f"خطا: {error}")
    else:
        print("ارتباط بین جدول‌ها: بدون خطا")

    if result["is_healthy"]:
        print("نتیجه: دیتابیس سالم است.")
    else:
        print("نتیجه: دیتابیس نیاز به بررسی دارد.")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
