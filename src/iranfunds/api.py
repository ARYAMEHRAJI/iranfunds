"""Minimal Investats API client with retries for temporary failures."""
import time
from urllib.parse import urljoin

import requests

from .config import API_KEY, API_SECRET, API_TIMEOUT, BASE_URL


def get_json(endpoint, params=None):
    """ارسال درخواست و تلاش مجدد در خطاهای موقت شبکه یا سرور."""
    if not BASE_URL or not API_KEY or not API_SECRET:
        raise RuntimeError("تنظیمات Investats را در فایل محلی .env وارد کنید.")
    if not BASE_URL.startswith(("http://", "https://")):
        raise RuntimeError("آدرس پایه باید با http:// یا https:// شروع شود.")

    url = urljoin(BASE_URL + "/", endpoint.lstrip("/"))
    headers = {"X-API-Key": API_KEY, "X-API-Secret": API_SECRET}
    retry_statuses = {429, 500, 502, 503, 504}
    last_error = None

    for attempt in range(4):
        try:
            response = requests.get(
                url, headers=headers, params=params or {}, timeout=API_TIMEOUT
            )
            if response.status_code not in retry_statuses or attempt == 3:
                response.raise_for_status()
                return response.json()

            retry_after = response.headers.get("Retry-After")
            try:
                delay = min(float(retry_after), 60) if retry_after else 5 * (2 ** attempt)
            except ValueError:
                delay = 5 * (2 ** attempt)
            last_error = requests.HTTPError(
                f"خطای موقت سرور: HTTP {response.status_code}"
            )
        except (requests.Timeout, requests.ConnectionError) as exc:
            last_error = exc
            delay = 5 * (2 ** attempt)
            if attempt == 3:
                raise

        if attempt < 3:
            time.sleep(delay)

    raise RuntimeError(f"دریافت اطلاعات از {endpoint} ناموفق بود: {last_error}")
