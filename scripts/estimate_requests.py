"""محاسبه تعداد درخواست‌های احتمالی، بدون تماس با Investats."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from iranfunds.planner import estimate_requests, read_fund_counts


def main():
    parser = argparse.ArgumentParser(description="برآورد درخواست‌های API بدون اتصال")
    parser.add_argument("--max-pages", type=int, default=1)
    parser.add_argument("--fund-count", type=int)
    parser.add_argument("--matched-fund-count", type=int)
    args = parser.parse_args()

    if args.max_pages < 1:
        parser.error("--max-pages باید حداقل 1 باشد.")

    funds, matched = read_fund_counts()
    if args.fund_count is not None:
        funds = args.fund_count
    if args.matched_fund_count is not None:
        matched = args.matched_fund_count

    items, total = estimate_requests(funds, matched, args.max_pages)
    if funds == 0:
        print("هشدار: تعداد صندوق‌ها صفر است. برای تخمین دقیق، تعدادها را دستی وارد کنید.\n")
    print("برآورد حداکثر درخواست‌ها برای اجرای همه انواع داده (بدون اتصال به API)\n")
    print(f"تعداد صندوق‌ها: {funds}")
    print(f"صندوق‌های دارای دارایی متناظر: {matched}")
    print(f"حداکثر صفحه برای هر دسته: {args.max_pages}\n")
    for name, count in items.items():
        print(f"{name}: {count}")
    print(f"\nمجموع حداکثری: {total} درخواست")
    print("\nاین عدد اعتبار مصرفی نیست. هزینه هر endpoint هنوز مشخص نشده است.")


if __name__ == "__main__":
    main()
