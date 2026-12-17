"""Minimal and cautious Investats API client."""
from urllib.parse import urljoin
import requests
from .config import API_KEY, API_SECRET, API_TIMEOUT, BASE_URL


def get_json(endpoint, params=None):
    """Make one API request. No automatic retries or pagination."""
    if not BASE_URL or not API_KEY or not API_SECRET:
        raise RuntimeError("Set Investats settings in your local .env file.")
    if not BASE_URL.startswith("https://"):
        raise RuntimeError("API credentials will not be sent over plain HTTP. Ask Investats for HTTPS access.")

    response = requests.get(
        urljoin(BASE_URL + "/", endpoint.lstrip("/")),
        headers={"X-API-Key": API_KEY, "X-API-Secret": API_SECRET},
        params=params or {},
        timeout=API_TIMEOUT,
    )
    response.raise_for_status()
    return response.json()
