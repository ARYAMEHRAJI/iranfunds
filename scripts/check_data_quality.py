"""بررسی چند مورد ساده از کیفیت داده‌های ذخیره‌شده."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from iranfunds.report import check_data_quality


def main():
    try:
        result = check_data_quality()
    except FileNotFoundError as error:
        print(error)
        raise SystemExit(1)

    print("گزارش کیفیت داده‌ها")
    print("-" * 36)

    if result["empty_fields"]:
        print("فیلدهای ضروری خالی:")
        for item in result["empty_fields"]:
            print(f"- {item['table']}.{item['column']}: {item['count']} مورد")
    else:
        print("فیلد ضروری خالی پیدا نشد.")

    if result["duplicates"]:
        print("کلیدهای تکراری:")
        for item in result["duplicates"]:
            columns = ", ".join(item["columns"])
            print(f"- {item['table']} ({columns}): {item['count']} مورد")
    else:
        print("کلید تکراری پیدا نشد.")

    if result["foreign_key_errors"]:
        print(f"خطای ارتباط جدول‌ها: {len(result['foreign_key_errors'])} مورد")
    else:
        print("ارتباط بین جدول‌ها بدون خطاست.")

    print("نتیجه: " + ("داده‌ها از بررسی‌های پایه عبور کردند."
                       if result["is_clean"] else "موارد بالا نیاز به بررسی دارند."))


if __name__ == "__main__":
    main()
