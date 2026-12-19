"""Minimal Investats API client."""
from urllib.parse import urljoin
import requests
from .config import API_KEY, API_SECRET, API_TIMEOUT, BASE_URL


def get_json(endpoint, params=None):
    """یک درخواست به API می‌فرستد، بدون تلاش مجدد یا صفحه‌بندی خودکار."""
    if not BASE_URL or not API_KEY or not API_SECRET:
        raise RuntimeError("تنظیمات Investats را در فایل محلی .env وارد کنید.")
    if not BASE_URL.startswith(("http://", "https://")):
        raise RuntimeError("آدرس پایه باید با http:// یا https:// شروع شود.")

    response = requests.get(
        urljoin(BASE_URL + "/", endpoint.lstrip("/")),
        headers={"X-API-Key": API_KEY, "X-API-Secret": API_SECRET},
        params=params or {},
        timeout=API_TIMEOUT,
    )
    response.raise_for_status()
    return response.json()
