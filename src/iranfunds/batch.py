"""ساخت و اعتبارسنجی فرمان‌های دریافت داده."""

from datetime import date


def validate_sync_dates(start_date, end_date):
    """تاریخ‌ها را بررسی می‌کند."""
    try:
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
    except ValueError as error:
        raise ValueError("تاریخ باید معتبر و به شکل YYYY-MM-DD باشد.") from error
    if start.isoformat() != start_date or end.isoformat() != end_date:
        raise ValueError("تاریخ باید دقیقاً به شکل YYYY-MM-DD باشد.")
    if start > end:
        raise ValueError("تاریخ شروع نباید بعد از تاریخ پایان باشد.")


def build_sync_commands(start_date, end_date, page_size=100):
    """فرمان‌ها را به ترتیب وابستگی داده‌ها آماده می‌کند."""
    common = ["--start-date", start_date, "--end-date", end_date,
              "--page-size", str(page_size), "--max-pages", "1"]
    commands = [
        ["scripts/sync_reference_data.py", "--page-size", str(page_size), "--max-pages", "1"],
        ["scripts/sync_fund_website_data.py", "--kind", "profiles"],
        ["scripts/sync_fund_website_data.py", "--kind", "nav", *common],
        ["scripts/sync_fund_history.py", "--kind", "aum", *common],
        ["scripts/sync_selected_data.py", "--kind", "metadata", "--page-size", str(page_size)],
        ["scripts/sync_selected_data.py", "--kind", "returns", *common],
        ["scripts/sync_selected_data.py", "--kind", "returns_live", "--page-size", str(page_size)],
        ["scripts/sync_selected_data.py", "--kind", "trading_days", *common],
    ]

    for kind in ("alpha_beta", "sector_beta", "asset_allocation"):
        commands.append(["scripts/sync_fund_metrics.py", "--kind", kind, *common])

    for kind in ("portfolio", "turnover"):
        commands.append(["scripts/sync_fund_portfolio.py", "--kind", kind, *common])

    commands.append(["scripts/sync_fund_flow_data.py", *common])

    for kind in ("price_bubble", "gold_bubble", "silver_bubble", "ohlcv"):
        commands.append(["scripts/sync_market_data.py", "--kind", kind, *common])

    for kind in ("price_bubble_live", "gold_bubble_live", "silver_bubble_live",
                 "ohlcv_live", "cash_flow_live"):
        commands.append(["scripts/sync_market_data.py", "--kind", kind,
                         "--page-size", str(page_size), "--max-pages", "1"])

    return commands
