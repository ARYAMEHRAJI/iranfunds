# وضعیت پوشش ۱۴ نوع داده در IranFunds

این فهرست نشان می‌دهد برای هر داده چه مسیری در پروژه آماده شده است. آماده بودن کد به معنی تأیید دریافت زنده نیست. همه تست‌ها با پاسخ ساختگی اجرا می‌شوند.

## فهرست داده‌ها

1. **تاریخچه روزانه NAV صندوق‌ها**
   - مسیر: `/api/v2/fund-websites/nav`
   - ذخیره: `fund_nav`
   - اجرا: `python scripts/sync_fund_website_data.py --kind nav --start-date 2026-01-01 --end-date 2026-01-31`
   - نکته: اتصال پروفایل NAV به شناسه اصلی صندوق هنوز تأیید نشده است.

2. **مشخصات صندوق‌ها**
   - مسیر: `/api/v2/funds`
   - ذخیره: `funds`
   - اجرا: `python scripts/sync_reference_data.py`

3. **مشخصات دسته‌بندی صندوق‌ها**
   - مسیر: `/api/v2/funds/categories`
   - ذخیره: `fund_categories`
   - اجرا: همراه دریافت اطلاعات پایه.

4. **بازدهی تاریخی دارایی‌ها**
   - مسیر: `/api/v2/returns`
   - ذخیره: `asset_returns`
   - اجرا: `python scripts/sync_selected_data.py --kind returns --start-date 2026-01-01 --end-date 2026-01-31`

5. **بازدهی زنده دارایی‌ها**
   - مسیر: `/api/v2/returns/live`
   - ذخیره: `asset_returns_live`
   - اجرا: `python scripts/sync_selected_data.py --kind returns_live`

6. **آلفا و بتای صندوق‌ها**
   - مسیرها: `/api/v2/funds/alpha-beta` و `/api/v2/funds/sector-beta`
   - ذخیره: `fund_risk_metrics`
   - اجرا: `python scripts/sync_fund_metrics.py --kind alpha_beta --start-date 2026-01-01 --end-date 2026-01-31` و برای بتای بخشی `--kind sector_beta`.

7. **اندازه و دارایی تحت مدیریت صندوق‌ها (AUM)**
   - مسیر: `/api/v2/funds/aum`
   - ذخیره: `fund_aum`
   - اجرا: `python scripts/sync_fund_history.py --kind aum --start-date 2026-01-01 --end-date 2026-01-31`

8. **وزن کلاس‌های دارایی صندوق‌ها**
   - مسیر: `/api/v2/funds/asset-allocation`
   - ذخیره: `fund_asset_allocations`
   - اجرا: `python scripts/sync_fund_metrics.py --kind asset_allocation --start-date 2026-01-01 --end-date 2026-01-31`

9. **پرتفوی صندوق‌ها**
   - مسیر: `/api/v2/funds/portfolio`
   - ذخیره: `fund_portfolio`
   - اجرا: `python scripts/sync_fund_portfolio.py --kind portfolio --start-date 2026-01-01 --end-date 2026-01-31`

10. **مشخصات تکمیلی صندوق‌های قابل معامله (ETF)**
    - مسیر: `/api/v2/funds/metadata`
    - ذخیره: `fund_metadata`
    - اجرا: `python scripts/sync_selected_data.py --kind metadata`

11. **روزهای معاملاتی بازار**
    - مسیر: `/api/v2/trading-days`
    - ذخیره: `trading_days`
    - اجرا: `python scripts/sync_selected_data.py --kind trading_days --start-date 2026-01-01 --end-date 2026-01-31`

12. **حباب صندوق‌ها، طلا و نقره**
    - مسیرها: `/api/v2/funds/price-bubble`، `/gold-bubble` و `/silver-bubble` به‌همراه مسیرهای زنده
    - ذخیره: `fund_price_bubbles` و `fund_metal_bubbles`
    - اجرا: `python scripts/sync_market_data.py --kind price_bubble --start-date 2026-01-01 --end-date 2026-01-31` و به همین شکل `gold_bubble` و `silver_bubble`.

13. **گردش پرتفوی صندوق‌ها**
    - مسیر: `/api/v2/funds/portfolio-turnover`
    - ذخیره: `fund_portfolio_turnover`
    - اجرا: `python scripts/sync_fund_portfolio.py --kind turnover --start-date 2026-01-01 --end-date 2026-01-31`

14. **جریان نقدینگی صندوق‌ها**
    - مسیرها: `/api/v2/cash-flow/assets` و `/api/v2/cash-flow/assets/live`
    - ذخیره: `asset_cash_flows` و `asset_cash_flows_live`
    - اجرا: `python scripts/sync_fund_flow_data.py --start-date 2026-01-01 --end-date 2026-01-31`

15. **ارزش معاملات دارایی‌ها**
    - مسیرها: `/api/v2/ohlcv` و `/api/v2/ohlcv/live`
    - ذخیره: `asset_ohlcv` با بازه روزانه
    - اجرا: `python scripts/sync_market_data.py --kind ohlcv --start-date 2026-01-01 --end-date 2026-01-31`

## نکات مهم

- فهرست بالا ۱۵ ردیف دارد، چون بازدهی تاریخی و زنده جدا شده‌اند. در فهرست اولیه، این دو یک گروه محسوب می‌شدند.
- دریافت داده‌های تاریخی و زنده در مسیرهای جدا انجام می‌شود. داده زنده آخرین وضعیت را به‌روزرسانی می‌کند و آرشیو لحظه‌به‌لحظه نمی‌سازد.
- دریافت NAV از منبع وب‌سایت صندوق‌هاست. تا وقتی نگاشت شماره ثبت و زیرواحد به شناسه Investats تأیید نشود، نباید NAV را به صندوق اشتباه نسبت داد.
- همه دریافت‌ها فقط از Investats API طراحی شده‌اند. هیچ منبع جایگزین یا وب‌اسکرپینگی استفاده نمی‌شود.
- اتصال زنده هنوز انجام نشده است. پیش از اجرا باید آدرس HTTPS، روش احراز هویت، هزینه مسیرها و روش استعلام اعتبار از ارائه‌دهنده تأیید شوند.
