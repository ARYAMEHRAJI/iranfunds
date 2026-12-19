"""آزمایش محدود مسیرهای تجمیعی جریان پول."""

import json
import requests
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from iranfunds.api import get_json

# فقط یک ردیف از هر مسیر برای بررسی دسترسی
tests = [
    ("/api/v2/cash-flow/fund-categories", {
        "start_date": "2026-12-17",
        "end_date": "2026-12-19",
        "limit": 1,
        "offset": 0,
    }),
    ("/api/v2/cash-flow/industries", {
        "start_date": "2026-12-17",
        "end_date": "2026-12-19",
        "limit": 1,
        "offset": 0,
    }),
]

for endpoint, params in tests:
    print("\nمسیر:", endpoint)

    try:
        result = get_json(endpoint, params)
        rows = result.get("data") if isinstance(result, dict) else None

        if not isinstance(rows, list):
            print("ساختار پاسخ نامعتبر است.")
            continue

        print("وضعیت: موفق")
        print("تعداد ردیف:", len(rows))
        print("اطلاعات صفحه:", json.dumps(result.get("meta", {}), ensure_ascii=False))

        if rows:
            print("نمونه:", json.dumps(rows[0], ensure_ascii=False))
        else:
            print("داده‌ای در این بازه برنگشت.")

    except requests.exceptions.HTTPError as error:
        print("کد پاسخ:", error.response.status_code)
        print("متن خطا:", error.response.text[:1500])
    except Exception as error:
        print("خطا:", str(error))
