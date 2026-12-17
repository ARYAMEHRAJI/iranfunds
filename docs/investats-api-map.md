# نقشه مسیرهای Investats API برای IranFunds

## ممیزی تفصیلی
جزئیات پارامترها، فیلدهای پاسخ، موارد اصلاح‌شده و ابهام‌های مستندات در [ممیزی مسیرهای API](endpoint-audit.md) آمده است.

## منبع و محدودیت
این نقشه بر اساس OpenAPI ارائه‌شده است و اتصال زنده را تأیید نمی‌کند. سند OpenAPI آدرس سرور، روش احراز هویت، هزینه اعتبار هر مسیر و endpoint استعلام اعتبار را مشخص نکرده است.

## مسیرهای مورد استفاده

### اطلاعات مرجع و NAV
- `GET /api/v2/assets` ← `assets`
- `GET /api/v2/funds` ← `funds`
- `GET /api/v2/funds/categories` ← `fund_categories`
- `GET /api/v2/funds/metadata` ← `funds` و `fund_metadata`
- `GET /api/v2/fund-websites/funds` ← `fund_website_profiles`
- `GET /api/v2/fund-websites/nav` ← `fund_nav`

### بازدهی، AUM و ریسک
- `GET /api/v2/returns` ← `asset_returns`
- `GET /api/v2/returns/live` ← `asset_returns_live`
- `GET /api/v2/funds/aum` ← `fund_aum`
- `GET /api/v2/funds/alpha-beta` و `/api/v2/funds/sector-beta` ← `fund_risk_metrics`
- `GET /api/v2/trading-days` ← `trading_days`

### ترکیب دارایی و پرتفوی
- `GET /api/v2/funds/asset-allocation` ← `fund_asset_allocations`
- `GET /api/v2/funds/portfolio` ← `fund_portfolio`
- `GET /api/v2/funds/portfolio-turnover` ← `fund_portfolio_turnover`

### حباب، جریان نقدینگی و معاملات
- `GET /api/v2/funds/price-bubble` و مسیر زنده ← `fund_price_bubbles`
- `GET /api/v2/funds/gold-bubble` و مسیر زنده ← `fund_metal_bubbles` با نوع طلا
- `GET /api/v2/funds/silver-bubble` و مسیر زنده ← `fund_metal_bubbles` با نوع نقره
- `GET /api/v2/cash-flow/assets` ← `asset_cash_flows`
- `GET /api/v2/cash-flow/assets/live` ← `asset_cash_flows_live`
- `GET /api/v2/ohlcv` و مسیر زنده ← `asset_ohlcv`

## قواعد شناسایی و کیفیت
- برای اتصال دارایی‌ها از `investats_id` استفاده می‌شود.
- صندوق‌های قابل معامله از مسیر متادیتای کامل دریافت می‌شوند.
- NAV وب‌سایت با شماره ثبت و زیرواحد شناسایی می‌شود. نگاشت آن به صندوق اصلی باید با داده معتبر تأیید شود.
- حباب عمومی، طلا و نقره در مسیرهای جدا دریافت می‌شوند.
- جریان حقیقی معاملات دارایی با خالص جریان صدور/ابطال در AUM یکسان نیست.
- پرتفوی صندوق‌ها از مسیر `/funds/portfolio` دریافت می‌شود. مسیر Codal مربوط به پرتفوی شرکت‌های هلدینگ خارج از این پروژه است.
- بازدهی‌های تاریخی و زنده، تاریخچه NAV روزانه نیستند. برای محاسبه ریسک و شاخص‌های پروژه باید از سری NAV یا قیمت استفاده شود.
- مسیرهای زنده آخرین snapshot را به‌روزرسانی می‌کنند و تاریخچه کامل درون‌روزی نمی‌سازند.

## خارج از محدوده انتخاب‌شده
اطلاعات ترکیب سرمایه‌گذاران، ترکیب تفصیلی وب‌سایت، معاملات تفکیکی خریدوفروش پرتفوی، اهرم، ظرفیت صدور، ذخیره درآمد ثابت، وزن فلزات و صنایع و اطلاعات پرتفوی هلدینگ‌ها در این نسخه دریافت یا ذخیره نمی‌شوند.
