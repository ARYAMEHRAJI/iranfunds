"""نمایش وضعیت جدول‌های موردنیاز پروژه."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from iranfunds.report import get_data_coverage


def main():
    try:
        report = get_data_coverage()
    except FileNotFoundError as error:
        print(error)
        raise SystemExit(1)

    print("گزارش پوشش داده‌های پروژه")
    print("-" * 36)
    for item in report:
        labels = {
            "missing_table": "جدول موردنیاز وجود ندارد",
            "empty": "جدول خالی است",
            "partial": "بخشی از جدول‌ها داده دارند",
            "complete": "داده‌ها ثبت شده‌اند",
        }
        print(f"{item['section']}: {labels[item['status']]}")
        for table, count in item["tables"].items():
            value = "وجود ندارد" if count is None else f"{count:,} رکورد"
            print(f"  - {table}: {value}")


if __name__ == "__main__":
    main()
