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
        status = "جدول‌ها موجودند" if item["is_available"] else "جدول ناقص است"
        print(f"{item['section']}: {status}")
        for table, count in item["tables"].items():
            value = "وجود ندارد" if count is None else f"{count:,} رکورد"
            print(f"  - {table}: {value}")


if __name__ == "__main__":
    main()
