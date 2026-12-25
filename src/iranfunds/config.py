"""Small project configuration."""
import os
from dotenv import load_dotenv

load_dotenv()


def _secret(name, default=""):
    """Read deployment secrets without ever storing credentials in source code."""
    value = os.getenv(name)
    if value:
        return value
    try:
        import streamlit as st
        return str(st.secrets.get(name, default))
    except Exception:
        return default


BASE_URL = _secret("INVESTATS_BASE_URL").rstrip("/")
API_KEY = _secret("INVESTATS_API_KEY")
API_SECRET = _secret("INVESTATS_API_SECRET")
API_TIMEOUT = int(_secret("API_TIMEOUT", "20"))
MONTHLY_CREDIT_LIMIT = 6_441_600
MINUTE_CREDIT_LIMIT = 610
