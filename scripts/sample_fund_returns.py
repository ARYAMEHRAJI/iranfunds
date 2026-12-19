"""یک نمونه بسیار کوچک از بازدهی صندوق‌ها می‌گیرد."""
import json
import sys
from pathlib import Path

# مسیر پوشه کدهای پروژه را اضافه می‌کنیم.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from iranfunds.api import get_json


def main():
    # این مسیر طبق اعلام ارائه‌دهنده رایگان است.
    before = get_json("/api/v2/account/usage")

    # فقط یک ردیف از بازدهی صندوق‌ها، در یک بازه کوتاه
    params = {
        "from": "2026-12-18",
        "to": "2026-12-19",
        "limit": 1,
        "offset": 0,
    }
    result = get_json("/api/v2/funds/returns", params=params)

    # پاسخ خام را برای بررسی ساختار نگه می‌داریم.
    Path("data").mkdir(exist_ok=True)
    Path("data/fund-returns-sample.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    after = get_json("/api/v2/account/usage")

    print("=== مصرف قبل از درخواست ===")
    print(json.dumps(before, ensure_ascii=False, indent=2))
    print("=== پاسخ نمونه بازدهی ===")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print("=== مصرف بعد از درخواست ===")
    print(json.dumps(after, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
