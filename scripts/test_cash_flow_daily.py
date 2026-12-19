"""آزمایش محدود مسیر روزانه جریان پول یک صندوق."""

import json
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from iranfunds.api import get_json

# شناسه صندوق آبنوس برای آزمایش یک ردیفی
params = {
    "investats_id": ["tse:40912525017440979"],
    "start_date": "2026-12-17",
    "end_date": "2026-12-19",
    "limit": 1,
    "offset": 0,
}

try:
    result = get_json("/api/v2/cash-flow/assets", params)
    rows = result.get("data") if isinstance(result, dict) else None

    if not isinstance(rows, list):
        raise ValueError("ساختار پاسخ شامل data[] نیست.")

    print("وضعیت درخواست: موفق")
    print("تعداد ردیف دریافتی:", len(rows))
    print("اطلاعات صفحه:", json.dumps(result.get("meta", {}), ensure_ascii=False))

    if rows:
        print("نام فیلدها:", ", ".join(rows[0].keys()))
        print("نمونه پاسخ:", json.dumps(rows[0], ensure_ascii=False))
    else:
        print("درخواست موفق بود، اما داده‌ای برنگشت.")

except requests.exceptions.HTTPError as error:
    print("کد پاسخ:", error.response.status_code)
    print("متن خطای API:", error.response.text[:4000])
    raise
