"""یک صندوق واقعی می‌گیرد و بازدهی همان صندوق را آزمایش می‌کند."""
import json
import sys
from pathlib import Path

import requests

# مسیر کدهای پروژه را اضافه می‌کنیم.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from iranfunds.api import get_json


def find_fund(value):
    """اولین ردیف صندوق را در پاسخ API پیدا می‌کند."""
    if isinstance(value, dict):
        if value.get("investats_id"):
            return value
        for item in value.values():
            found = find_fund(item)
            if found:
                return found
    elif isinstance(value, list):
        for item in value:
            found = find_fund(item)
            if found:
                return found
    return None


def main():
    # استعلام مصرف پیش از دریافت داده
    before = get_json("/api/v2/account/usage")

    # فقط یک ردیف از فهرست صندوق‌ها می‌گیریم.
    funds = get_json("/api/v2/funds", params={"limit": 1, "offset": 0})
    fund = find_fund(funds)

    Path("data").mkdir(exist_ok=True)
    Path("data/fund-sample.json").write_text(
        json.dumps(funds, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    if not fund:
        print("پاسخ صندوق دریافت شد، اما investats_id در ساختار پاسخ پیدا نشد.")
        print(json.dumps(funds, ensure_ascii=False, indent=2)[:5000])
        raise RuntimeError("شناسه صندوق در پاسخ API پیدا نشد.")

    investats_id = fund["investats_id"]
    print("شناسه صندوق:", investats_id)
    print("نماد صندوق:", fund.get("symbol", "نامشخص"))

    # فقط یک ردیف بازدهی برای همان صندوق می‌گیریم.
    params = {
        "investats_id": investats_id,
        "start_date": "2026-12-06",
        "end_date": "2026-12-15",
        "limit": 1,
        "offset": 0,
    }
    try:
        returns = get_json("/api/v2/returns", params=params)
    except requests.HTTPError as error:
        print("کد خطای بازدهی:", error.response.status_code)
        print("پاسخ API:", error.response.text[:1000])
        raise

    Path("data/fund-returns-sample.json").write_text(
        json.dumps(returns, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    after = get_json("/api/v2/account/usage")
    print("=== مشخصات صندوق ===")
    print(json.dumps(fund, ensure_ascii=False, indent=2))
    print("=== بازدهی همان صندوق ===")
    print(json.dumps(returns, ensure_ascii=False, indent=2))
    print("=== مصرف قبل ===")
    print(json.dumps(before, ensure_ascii=False, indent=2))
    print("=== مصرف بعد ===")
    print(json.dumps(after, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
