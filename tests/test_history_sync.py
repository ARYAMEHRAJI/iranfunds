"""تاریخچه AUM در نسخه فعلی غیرفعال است."""
from iranfunds import sync
import pytest


def test_aum_history_is_disabled():
    with pytest.raises(ValueError):
        sync.sync_fund_history("aum", "2026-12-01", "2026-12-31")
