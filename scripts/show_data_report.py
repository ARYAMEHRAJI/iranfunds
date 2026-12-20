"""نمایش تعداد رکوردهای ذخیره‌شده در دیتابیس."""

import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from iranfunds.report import get_table_counts
from iranfunds.recommendation import classify_fund, fund_strategy


LABELS = {
    "assets": "دارایی‌ها",
    "fund_categories": "دسته‌بندی صندوق‌ها",
    "funds": "صندوق‌ها",
    "fund_metadata": "مشخصات ETFها",
    "fund_website_profiles": "پروفایل NAV",
    "fund_nav": "تاریخچه NAV",
    "fund_aum": "ارزش دارایی صندوق‌ها",
    "fund_risk_metrics": "آلفا و بتا",
    "fund_asset_allocations": "وزن کلاس دارایی",
    "fund_portfolio": "پرتفوی صندوق‌ها",
    "fund_portfolio_turnover": "گردش پرتفوی",
    "asset_cash_flows": "جریان نقدینگی تاریخی",
    "fund_price_bubbles": "حباب صندوق‌ها",
    "fund_metal_bubbles": "حباب طلا و نقره",
    "trading_days": "روزهای معاملاتی",
    "api_raw_data": "پاسخ‌های خام API",
    "api_sync_log": "گزارش اجراها",
    "api_sync_coverage": "بازه‌های دریافت‌شده",
    "asset_returns": "بازدهی تاریخی",
    "asset_returns_live": "بازدهی زنده",
    "asset_ohlcv": "ارزش معاملات",
    "asset_cash_flows_live": "جریان نقدینگی زنده",
}


def main():
    try:
        counts = get_table_counts()
    except FileNotFoundError as error:
        print(error)
        raise SystemExit(1)

    print("گزارش دیتابیس IranFunds")
    print("-" * 36)
    for table, count in counts.items():
        value = "جدول موجود نیست" if count is None else f"{count:,} رکورد"
        print(f"{LABELS[table]}: {value}")

    with sqlite3.connect("file:data/iranfunds.db?mode=ro", uri=True) as db:
        rows = db.execute(
            "SELECT name, category_name FROM funds WHERE active = 1 ORDER BY category_name, name"
        ).fetchall()
    print()
    print("دسته‌بندی‌های واقعی ثبت‌شده در دیتابیس")
    print("-" * 36)
    category_counts = {}
    for _, category in rows:
        label = category or "بدون دسته‌بندی"
        category_counts[label] = category_counts.get(label, 0) + 1
    for label, count in sorted(category_counts.items(), key=lambda item: item[1], reverse=True):
        print(f"{label}: {count:,} صندوق")

    print()
    print("خروجی طبقه‌بندی تحلیلی ایران‌فاندز")
    print("-" * 36)
    asset_counts, strategy_counts = {}, {}
    for name, category in rows:
        item = {"name": name, "category_name": category}
        asset = classify_fund(item)
        strategy = fund_strategy(item)
        asset_counts[asset] = asset_counts.get(asset, 0) + 1
        strategy_counts[strategy] = strategy_counts.get(strategy, 0) + 1
    print("گروه دارایی:")
    for label, count in sorted(asset_counts.items(), key=lambda item: item[1], reverse=True):
        print(f"- {label}: {count:,}")
    print("سبک صندوق:")
    for label, count in sorted(strategy_counts.items(), key=lambda item: item[1], reverse=True):
        print(f"- {label}: {count:,}")

    print()
    print("موارد نیازمند بازبینی دسته‌بندی")
    mismatches = []
    for name, category in rows:
        item = {"name": name, "category_name": category}
        strategy = fund_strategy(item)
        label = category or ""
        if ("بخشی" in label and strategy != "بخشی") or ("شاخصی" in label and strategy != "شاخصی") or ("اهرم" in label and strategy != "اهرمـی"):
            mismatches.append((name, category, strategy))
    if mismatches:
        for name, category, strategy in mismatches:
            print(f"- {name} | {category} | تشخیص: {strategy}")
    else:
        print("مغایرتی در دسته‌های بخشی، شاخصی و اهرمی پیدا نشد.")


if __name__ == "__main__":
    main()
