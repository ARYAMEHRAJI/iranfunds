"""نمایش تعداد رکوردهای ذخیره‌شده در دیتابیس."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from iranfunds.report import get_table_counts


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


if __name__ == "__main__":
    main()
