"""Small project configuration."""
import os
from dotenv import load_dotenv

load_dotenv()

BASE_URL = os.getenv("INVESTATS_BASE_URL", "").rstrip("/")
API_KEY = os.getenv("INVESTATS_API_KEY", "")
API_SECRET = os.getenv("INVESTATS_API_SECRET", "")
API_TIMEOUT = int(os.getenv("API_TIMEOUT", "20"))
MONTHLY_CREDIT_LIMIT = 6_441_600
MINUTE_CREDIT_LIMIT = 610
