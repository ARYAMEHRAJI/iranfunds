"""تاریخچه پرتفوی در نسخه فعلی غیرفعال است."""
from iranfunds import sync
import pytest


def test_portfolio_history_is_disabled():
    with pytest.raises(ValueError):
        sync.sync_fund_portfolio_data("portfolio", "2026-12-01", "2026-12-31")


def test_turnover_history_is_disabled():
    with pytest.raises(ValueError):
        sync.sync_fund_portfolio_data("turnover", "2026-12-01", "2026-12-31")
