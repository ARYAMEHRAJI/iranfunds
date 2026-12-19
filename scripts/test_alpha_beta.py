"""آزمایش کم‌هزینه آلفا و بتا، فقط یک ردیف و بدون ذخیره در دیتابیس."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from iranfunds.api import get_json

endpoint = "/api/v2/funds/alpha-beta"
params = {
    "start_date": "2026-11-19",
    "end_date": "2026-12-17",
    "limit": 1,
    "offset": 0,
}

try:
    result = get_json(endpoint, params)
    rows = result.get("data") if isinstance(result, dict) else None

    if not isinstance(rows, list):
        raise ValueError("ساختار پاسخ شامل data[] نیست.")

    print("وضعیت درخواست: موفق")
    print("تعداد ردیف دریافتی:", len(rows))
    print("اطلاعات صفحه:", json.dumps(result.get("meta", {}), ensure_ascii=False))

    if rows:
        print("نام فیلدهای نمونه:", ", ".join(rows[0].keys()))
        print("نمونه پاسخ:", json.dumps(rows[0], ensure_ascii=False))

    if not rows:
        print("درخواست موفق بود، اما در این بازه داده‌ای برنگشت.")

except Exception as error:
    print("آزمایش ناموفق:", str(error))
    raise
