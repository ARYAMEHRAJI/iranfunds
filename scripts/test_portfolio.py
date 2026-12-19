"""آزمایش یک ردیف از پرتفوی صندوق."""

import json
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from iranfunds.api import get_json

# شناسه صندوق آبنوس برای آزمایش محدود
params = {
    "investats_id": ["tse:40912525017440979"],
    "start_date": "2026-11-19",
    "end_date": "2026-12-17",
    "limit": 1,
    "offset": 0,
}

try:
    result = get_json("/api/v2/funds/portfolio", params)
except requests.HTTPError as error:
    print("کد پاسخ:", error.response.status_code)
    print("متن خطای API:", error.response.text[:4000])
    raise SystemExit(1)

rows = result.get("data") if isinstance(result, dict) else None
if not isinstance(rows, list):
    raise ValueError("ساختار پاسخ شامل data[] نیست.")

print("وضعیت درخواست: موفق")
print("تعداد ردیف:", len(rows))
print("اطلاعات صفحه:", json.dumps(result.get("meta", {}), ensure_ascii=False))
if rows:
    print("فیلدها:", ", ".join(rows[0].keys()))
    print("نمونه:", json.dumps(rows[0], ensure_ascii=False))
