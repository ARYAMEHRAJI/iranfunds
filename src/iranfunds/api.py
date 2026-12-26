"""Minimal Investats API client with safe retries for temporary failures."""
import time
from urllib.parse import urljoin

import requests

from .config import API_KEY, API_SECRET, API_TIMEOUT, BASE_URL


def get_json(endpoint, params=None):
    """در خطای محدودیت API یا قطعی موقت، با مکث دوباره تلاش می‌کند."""
    if not BASE_URL or not API_KEY or not API_SECRET:
        raise RuntimeError("تنظیمات Investats را در فایل محلی .env وارد کنید.")
    if not BASE_URL.startswith(("http://", "https://")):
        raise RuntimeError("آدرس پایه باید با http:// یا https:// شروع شود.")

    url = urljoin(BASE_URL + "/", endpoint.lstrip("/"))
    headers = {"X-API-Key": API_KEY, "X-API-Secret": API_SECRET}
    retry_statuses = {429, 500, 502, 503, 504}
    last_error = None

    # حداکثر ۶ تلاش. برای 429 در نبود Retry-After یک دقیقه صبر می‌کنیم
    # تا پنجره محدودیت ۶۱۰ اعتبار در دقیقه فرصت بازنشانی داشته باشد.
    for attempt in range(6):
        try:
            response = requests.get(
                url, headers=headers, params=params or {}, timeout=API_TIMEOUT
            )
            if response.status_code not in retry_statuses or attempt == 5:
                response.raise_for_status()
                return response.json()

            retry_after = response.headers.get("Retry-After")
            if response.status_code == 429:
                try:
                    delay = min(max(float(retry_after), 1), 120) if retry_after else 60
                except ValueError:
                    delay = 60
            else:
                try:
                    delay = min(max(float(retry_after), 1), 60) if retry_after else min(5 * (2 ** attempt), 60)
                except ValueError:
                    delay = min(5 * (2 ** attempt), 60)

            last_error = requests.HTTPError(
                f"خطای موقت سرور: HTTP {response.status_code}"
            )
        except (requests.Timeout, requests.ConnectionError) as exc:
            last_error = exc
            delay = min(5 * (2 ** attempt), 60)
            if attempt == 5:
                raise

        if attempt < 5:
            time.sleep(delay)

    raise RuntimeError(f"دریافت اطلاعات از {endpoint} ناموفق بود: {last_error}")
