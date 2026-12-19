"""فهرست مسیرهای جایگزین NAV و روزهای معاملاتی را از مستندات می‌خواند."""

import json
import os
import requests

base = os.getenv("INVESTATS_BASE_URL", "http://5.61.25.227:37088")
url = base.rstrip("/") + "/openapi-v2.json"

response = requests.get(url, timeout=30)
response.raise_for_status()
spec = response.json()

words = ("nav", "trading", "fund-websites", "price-history", "history")
found = 0

for path, methods in spec.get("paths", {}).items():
    if not any(word in path.lower() for word in words):
        continue

    for method, details in methods.items():
        if method.lower() not in ("get", "post"):
            continue

        params = []
        for item in details.get("parameters", []):
            name = item.get("name")
            if name:
                params.append(name)

        print(json.dumps({
            "method": method.upper(),
            "path": path,
            "parameters": params,
            "summary": details.get("summary", "")
        }, ensure_ascii=False))
        found += 1

print("تعداد مسیرهای مرتبط:", found)
