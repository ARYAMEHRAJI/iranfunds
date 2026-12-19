"""بررسی مصرف اعتبار Investats بدون دریافت داده‌های صندوق‌ها."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from iranfunds.api import get_json


def main():
    result = get_json("/api/v2/account/usage")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
