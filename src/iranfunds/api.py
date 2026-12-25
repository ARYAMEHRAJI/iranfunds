"""Minimal Investats API client with retries for temporary server errors."""
import time
from urllib.parse import urljoin

import requests

from .config import API_KEY, API_SECRET, API_TIMEOUT, BASE_URL


def get_json(endpoint, params=None):
    """یک درخواست به API می‌فرستد و خطاهای موقت سرور را با مکث دوباره امتحان می‌کند."""
    if not BASE_URL or not API_KEY or not API_SECRET:
        raise RuntimeError("تنظیمات Investats را در فایل محلی .env وارد کنید.")
    if not BASE_URL.startswith(("http://", "https://")):
        raise RuntimeError("آدرس پایه باید با http:// یا https:// شروع شود.")

    url = urljoin(BASE_URL + "/", endpoint.lstrip("/"))
    headers = {"X-API-Key": API_KEY, "X-API-Secret": API_SECRET}
    retry_statuses = {429, 500, 502, 503, 504}

    for attempt in range(4):
        response = requests.get(
            url, headers=headers, params=params or {}, timeout=API_TIMEOUT
        )
        if response.status_code not in retry_statuses or attempt == 3:
            response.raise_for_status()
            return response.json()

        # در خطاهای موقت، فشار درخواست را کم می‌کنیم.
        retry_after = response.headers.get("Retry-After")
        try:
            delay = min(float(retry_after), 60) if retry_after else 3 * (2 ** attempt)
        except ValueError:
            delay = 3 * (2 ** attempt)
        time.sleep(delay)

    raise RuntimeError(f"دریافت اطلاعات از {endpoint} ناموفق بود.")
