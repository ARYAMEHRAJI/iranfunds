# IranFunds

سامانه تحلیل، مقایسه و رتبه‌بندی صندوق‌های سرمایه‌گذاری ایران و پیشنهاد سبد.

## اجرای داشبورد اولیه

پس از نصب وابستگی‌ها و آماده‌شدن دیتابیس محلی:

```bash
streamlit run app.py
```

داشبورد در حال حاضر فهرست صندوق‌ها را نمایش می‌دهد و امکان جست‌وجو، فیلتر دسته‌بندی و مقایسه اولیه حداکثر چهار صندوق را دارد. بخش تحلیل بازدهی، ریسک و پیشنهاد سبد در مراحل بعدی تکمیل می‌شود.

## بخش‌های اصلی
- مقایسه صندوق‌ها
- معرفی صندوق‌ها و امتیازدهی سبد

## پوشش داده‌ها
فهرست ۱۴ گروه داده انتخاب‌شده، مسیر دریافت و جدول ذخیره آن‌ها در [سند پوشش داده‌ها](docs/data-coverage.md) آمده است.

## راه‌اندازی
1. Python 3.10 یا بالاتر نصب کنید.
2. وابستگی‌ها را نصب کنید: `pip install -r requirements.txt`
3. فایل `.env.example` را به `.env` کپی کنید.
4. اطلاعات اتصال Investats را فقط در فایل محلی `.env` قرار دهید.
5. برای ساخت دیتابیس و دریافت محدود اطلاعات پایه اجرا کنید:

```bash
python scripts/sync_reference_data.py
```

## تخمین درخواست‌ها بدون اتصال

قبل از دریافت اطلاعات، می‌توانید تعداد درخواست‌های احتمالی را محاسبه کنید:

```bash
python scripts/estimate_requests.py
```

این دستور فقط دیتابیس محلی را می‌خواند و هیچ درخواستی به Investats نمی‌فرستد. برای برآورد با تعداد صندوق دلخواه:

```bash
python scripts/estimate_requests.py --fund-count 300 --matched-fund-count 280 --max-pages 2
```

خروجی، حداکثر تعداد درخواست‌هاست و **اعتبار مصرفی را نشان نمی‌دهد**. هزینه هر endpoint باید از ارائه‌دهنده دریافت شود.

## دریافت داده‌های انتخاب‌شده

تمام دریافت‌ها فقط از Investats API انجام می‌شوند. اجرای هر دستور محدود است و به‌صورت پیش‌فرض یک صفحه می‌گیرد.

### اطلاعات پایه و دسته‌ها
```bash
python scripts/sync_reference_data.py --page-size 100 --max-pages 1
```

### تاریخچه NAV وب‌سایت صندوق‌ها
```bash
python scripts/sync_fund_website_data.py --kind profiles
python scripts/sync_fund_website_data.py --kind nav --start-date 2026-01-01 --end-date 2026-01-31
```

### تاریخچه AUM
```bash
python scripts/sync_fund_history.py --kind aum --start-date 2026-01-01 --end-date 2026-01-31
```

### متادیتای ETF، بازدهی دارایی‌ها و تقویم
```bash
python scripts/sync_selected_data.py --kind metadata
python scripts/sync_selected_data.py --kind returns --start-date 2026-01-01 --end-date 2026-01-31
python scripts/sync_selected_data.py --kind returns_live
python scripts/sync_selected_data.py --kind trading_days --start-date 2026-01-01 --end-date 2026-01-31
```

### آلفا، بتا و وزن کلاس دارایی
```bash
python scripts/sync_fund_metrics.py --kind alpha_beta --start-date 2026-01-01 --end-date 2026-01-31
python scripts/sync_fund_metrics.py --kind sector_beta --start-date 2026-01-01 --end-date 2026-01-31
python scripts/sync_fund_metrics.py --kind asset_allocation --start-date 2026-01-01 --end-date 2026-01-31
```

### پرتفوی و گردش پرتفوی
```bash
python scripts/sync_fund_portfolio.py --kind portfolio --start-date 2026-01-01 --end-date 2026-12-31
python scripts/sync_fund_portfolio.py --kind turnover --start-date 2026-01-01 --end-date 2026-12-31
```

### جریان نقدینگی حقیقی
```bash
python scripts/sync_fund_flow_data.py --start-date 2026-01-01 --end-date 2026-01-31
```

### حباب صندوق‌ها و ارزش معاملات
```bash
python scripts/sync_market_data.py --kind price_bubble --start-date 2026-01-01 --end-date 2026-01-31
python scripts/sync_market_data.py --kind gold_bubble --start-date 2026-01-01 --end-date 2026-01-31
python scripts/sync_market_data.py --kind silver_bubble --start-date 2026-01-01 --end-date 2026-01-31
python scripts/sync_market_data.py --kind ohlcv --start-date 2026-01-01 --end-date 2026-01-31
```

برای دریافت آخرین تصویر زنده حباب و ارزش معاملات، از گزینه‌های `price_bubble_live`، `gold_bubble_live`، `silver_bubble_live` و `ohlcv_live` استفاده کنید.

## اجرای یک‌جای برنامه دریافت داده‌ها

برای دیدن فهرست همه مراحل، بدون ارسال درخواست به API:

```bash
python scripts/sync_all.py --start-date 2026-01-01 --end-date 2026-01-31
```

این حالت فقط ۲۳ فرمان را نمایش می‌دهد و هیچ داده‌ای دریافت نمی‌کند. برای اجرای واقعی باید گزینه `--execute` را آگاهانه اضافه کنید:

```bash
python scripts/sync_all.py --start-date 2026-01-01 --end-date 2026-01-31 --execute
```

اجرای واقعی به‌ترتیب انجام می‌شود و با اولین فرمان ناموفق متوقف خواهد شد. اندازه هر صفحه به‌صورت پیش‌فرض ۱۰۰ ردیف و تعداد صفحه‌ها یک است. این پروژه از آدرس HTTP اعلام‌شده توسط ارائه‌دهنده نیز پشتیبانی می‌کند. توجه کنید که در HTTP کلیدهای دسترسی رمزنگاری نمی‌شوند.

## گزارش وضعیت داده‌های ذخیره‌شده

برای مشاهده تعداد رکوردهای ذخیره‌شده در جدول‌های دیتابیس:

```bash
python scripts/show_data_report.py
```

این گزارش فقط دیتابیس محلی را می‌خواند، هیچ درخواستی به API نمی‌فرستد و دیتابیس را تغییر نمی‌دهد.

### آخرین وضعیت دریافت از API

برای مشاهده آخرین نتیجه دریافت هر مسیر، زمان شروع و پایان، تعداد ردیف‌ها و پیام خطا:

```bash
python scripts/show_sync_status.py
```

این دستور فقط سابقه ذخیره‌شده در دیتابیس محلی را می‌خواند و هیچ درخواستی به API نمی‌فرستد.

### بررسی سلامت دیتابیس

برای بررسی سالم بودن فایل دیتابیس و ارتباط بین جدول‌ها:

```bash
python scripts/check_database.py
```

این دستور فقط دیتابیس را می‌خواند و هیچ داده‌ای را تغییر نمی‌دهد.

### بررسی اولیه کیفیت داده‌ها

برای شناسایی فیلدهای ضروری خالی، کلیدهای تکراری و خطاهای ارتباط بین جدول‌ها:

```bash
python scripts/check_data_quality.py
```

این دستور فقط دیتابیس محلی را می‌خواند و اطلاعات را تغییر نمی‌دهد. بررسی‌ها پایه‌ای هستند و جایگزین بررسی صحت مقادیر مالی یا تأیید داده از منبع نیستند.

### گزارش پوشش داده‌های پروژه

برای مشاهده وجود جدول‌های مربوط به ۱۴ بخش اصلی داده‌های موردنیاز و تعداد رکوردهای هر جدول:

```bash
python scripts/show_data_coverage.py
```

این گزارش فقط دیتابیس محلی را می‌خواند و هیچ درخواستی به API ارسال نمی‌کند. علاوه بر وجود جدول، مشخص می‌کند جدول خالی است یا داده دارد. در بخش‌هایی که چند جدول دارند، وضعیت ناقص هم نمایش داده می‌شود.

## نکات مهم
- فایل `.env` و کلیدهای API نباید در GitHub بارگذاری شوند.
- بازه تاریخی را محدود انتخاب کنید و تعداد صفحه‌ها را بی‌دلیل افزایش ندهید.
- پاسخ خام هر صفحه در `api_raw_data` و نتیجه اجرا در `api_sync_log` ثبت می‌شود.
- داده‌های زنده به‌صورت آخرین وضعیت ذخیره می‌شوند، نه تاریخچه کامل تغییرات درون‌روزی.
- پوشش NAV وب‌سایت برای همه صندوق‌ها یکسان نیست. پروفایل NAV با شماره ثبت و زیرواحد شناسایی می‌شود و اتصال آن به شناسه اصلی صندوق نیازمند تأیید است.
- این نسخه بر اساس OpenAPI و پاسخ‌های ساختگی تست شده است. هنوز دریافت زنده موفقی از Investats انجام نشده است.
- اتصال HTTP مطابق راهنمای ارائه‌دهنده فعال است، اما کلیدها روی این اتصال رمزنگاری نمی‌شوند و ممکن است در مسیر شبکه دیده شوند. فقط در صورت پذیرش آگاهانه این ریسک از آن استفاده کنید.
- هزینه هر endpoint و جزئیات مسیر استعلام اعتبار هنوز باید با پاسخ واقعی سرویس بررسی شوند.
- تغییر schema برای دیتابیس تازه است. اگر دیتابیس قدیمی ساخته‌اید، پیش از جایگزینی آن از فایل خود نسخه پشتیبان بگیرید.

## مستندات
- [ممیزی دقیق مسیرها و فیلدهای Investats](docs/endpoint-audit.md)
- [برنامه کنترل مصرف اعتبار و زمان‌بندی دریافت](docs/credit-budget.md)
- [محدوده ۱۴ داده انتخاب‌شده](docs/selected-data-scope.md)
- [نقشه مسیرهای API](docs/investats-api-map.md)
- [طراحی دیتابیس](docs/database-design.md)
