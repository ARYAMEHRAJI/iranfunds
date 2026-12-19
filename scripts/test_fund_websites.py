"""آزمایش محدود فهرست صندوق‌های دارای NAV."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from iranfunds.api import get_json

endpoint = "/api/v2/fund-websites/funds"
params = {"limit": 1, "offset": 0}

result = get_json(endpoint, params)
rows = result.get("data") if isinstance(result, dict) else None
if not isinstance(rows, list):
    raise ValueError("ساختار پاسخ شامل data[] نیست.")

print("وضعیت درخواست: موفق")
print("تعداد ردیف:", len(rows))
print("اطلاعات صفحه:", json.dumps(result.get("meta", {}), ensure_ascii=False))
if rows:
    print("فیلدها:", ", ".join(rows[0].keys()))
    print("نمونه:", json.dumps(rows[0], ensure_ascii=False))
