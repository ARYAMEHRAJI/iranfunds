# ممیزی مسیرهای Investats API v2 برای IranFunds

## مبنای بررسی
این سند از روی فایل OpenAPI ارائه‌شده و کد شاخه `setup/iranfunds-foundation` تهیه شده است. این بررسی مستندات و کد است و به معنی تأیید اتصال زنده یا هزینه واقعی هر درخواست نیست.

## قواعد عمومی درخواست‌ها
- مسیرهای بررسی‌شده از نوع `GET` هستند.
- در بیشتر مسیرها پارامترهای `start_date` و `end_date` اختیاری‌اند و بازه‌ها شامل هر دو تاریخ می‌شوند.
- تاریخ ISO مانند `2026-12-01` و تاریخ شمسی مانند `1405-09-10` در توضیحات API پذیرفته شده‌اند. کد فعلی پروژه برای ورودی تاریخی ISO می‌خواهد.
- `limit` پیش‌فرض API برابر 500 و سقف آن 5000 ردیف است.
- `offset` از صفر شروع می‌شود و سقف مستندشده آن 1,000,000 است.
- `sort`، `fields` و `jalali` در بسیاری از مسیرها وجود دارند.
- آرایه شناسه‌ها با پارامتر `investats_id` قابل ارسال است. برای اتصال رکوردها باید از این شناسه استفاده شود، نه نماد به‌تنهایی.
- در کد پروژه، تعداد صفحه و اندازه صفحه محدود است. مقدار پیش‌فرض اکثر همگام‌سازی‌ها یک صفحه است و در صورت وجود صفحه بعد، وضعیت `partial` ثبت می‌شود.
- استفاده از پارامتر `fields` می‌تواند پاسخ را کوچک‌تر کند، اما مستندات مشخص نمی‌کنند که این کار اعتبار مصرفی را هم کاهش می‌دهد.

## مسیرها و داده‌های موردنیاز

### اطلاعات مرجع
| مسیر | کاربرد | فیلدهای کلیدی |
|---|---|---|
| `/api/v2/funds/categories` | دسته‌بندی صندوق‌ها | `category_id`, `name`, `funds` |
| `/api/v2/funds` | فهرست و مشخصات پایه صندوق‌ها | `investats_id`, `symbol`, `name`, `category_id`, `manager`, `aum`, `registration_number` |
| `/api/v2/assets` | اطلاعات دارایی متناظر با صندوق‌ها | `investats_id`, `source`, `asset_type`, `symbol`, `name` |

### NAV وب‌سایت صندوق‌ها
| مسیر | کاربرد | فیلدهای کلیدی |
|---|---|---|
| `/api/v2/fund-websites/funds` | فهرست صندوق‌های دارای پوشش وب‌سایتی | `registration_number`, `fund_subunit`, `fund_name`, `ins_code`, `first_date`, `last_date`, `days` |
| `/api/v2/fund-websites/nav` | NAV روزانه و اطلاعات واحدها | `date`, `registration_number`, `fund_subunit`, `issuance_nav`, `redemption_nav`, `statistical_nav`, `net_asset`, `units_total`, `investor_count` |

**نکته نگاشت:** مسیر NAV با `registration_number` و `fund_subunit` فیلتر می‌شود. در حال حاضر اتصال قطعی این دو مقدار به `funds.investats_id` تأیید نشده است. به همین دلیل `fund_id` در پروفایل‌ها فعلاً خالی می‌ماند و NAV بدون نگاشت معتبر به صندوق اصلی نسبت داده نمی‌شود.

### متادیتا، بازدهی، AUM و ریسک
| مسیر | کاربرد | فیلدهای کلیدی |
|---|---|---|
| `/api/v2/funds/metadata` | مشخصات تکمیلی ETFها | `initiation_date`, `manager`, `custodian`, `guarantor`, `auditor`, `website`, `fund_type_id`, `codal_symbol` |
| `/api/v2/returns` | بازدهی تاریخی دارایی‌ها | `date`, `investats_id`, `close`, `return_1d`, `return_7d`, `return_30d`, `return_90d`, `return_180d`, `return_365d` |
| `/api/v2/returns/live` | آخرین بازدهی زنده | `updated_at`, `investats_id`, `close`, بازدهی‌های دوره‌ای |
| `/api/v2/funds/aum` | تاریخچه روزانه اندازه صندوق | `date`, `investats_id`, `aum`, `units`, `redemption_nav`, `nav_return`, `net_fund_flow` |
| `/api/v2/funds/alpha-beta` | آلفا و بتای صندوق | `date`, `investats_id`, `alpha_pct`, `beta` |
| `/api/v2/funds/sector-beta` | آلفا و بتای صندوق‌های بخشی نسبت به صنعت | `date`, `investats_id`, `alpha_pct`, `beta`, `industry_id`, `industry` |
| `/api/v2/trading-days` | روزهای باز بودن بورس تهران | `date` |

### تخصیص دارایی، پرتفوی و گردش پرتفوی
| مسیر | کاربرد | فیلدهای کلیدی |
|---|---|---|
| `/api/v2/funds/asset-allocation` | وزن کلاس‌های دارایی | `stock_pct`, `bond_pct`, `deposit_pct`, `cash_pct`, `other_pct`, `top5_pct` |
| `/api/v2/funds/portfolio` | ترکیب ماهانه پرتفوی صندوق | `holding`, `holding_symbol`, `holding_investats_id`, `quantity`, `market_value`, `weight` و فیلدهای خریدوفروش |
| `/api/v2/funds/portfolio-turnover` | گردش ماهانه پرتفوی | `purchases`, `sales`, `net_purchases`, `turnover_pct`, `gross_turnover_pct` |

**نکته معاملات:** پاسخ `/funds/portfolio` خودش فیلدهای `purchased_quantity`، `purchase_cost`، `sold_quantity` و `sale_proceeds` را دارد. بنابراین مسیر جداگانه `/funds/portfolio-trades` برای محدوده فعلی ضروری نیست و در این نسخه استفاده نمی‌شود.

### حباب و جریان نقدینگی
| مسیر | کاربرد | فیلدهای کلیدی |
|---|---|---|
| `/api/v2/funds/price-bubble` و `/live` | حباب عمومی قیمت صندوق | `date`, `investats_id`, `bubble` |
| `/api/v2/funds/gold-bubble` و `/live` | حباب صندوق طلا | حباب سکه و شمش، وزن‌ها، حباب قیمتی، ذاتی و کل |
| `/api/v2/funds/silver-bubble` و `/live` | حباب صندوق نقره | حباب شمش، وزن نقره، حباب قیمتی، ذاتی و کل |
| `/api/v2/cash-flow/assets` | جریان روزانه پول حقیقی | `date`, `investats_id`, `individual_cash_flow`, `individual_buy_value`, `individual_sell_value`, سرانه خرید و فروش |
| `/api/v2/cash-flow/assets/live` | آخرین تصویر جریان پول درون‌روزی امروز | فیلدهای جریان حقیقی و `updated_at` |

## روش دریافت آخرین snapshot برای شاخص‌های صندوق

برای مسیرهای زیر، هر صندوق به‌صورت مستقل با پارامترهای `investats_id=[شناسه]`, `limit=1`, `offset=0` و `sort=-date` درخواست می‌شود:
- `/api/v2/funds/aum`
- `/api/v2/funds/alpha-beta`
- `/api/v2/funds/asset-allocation`
- در صورت استفاده، `/api/v2/funds/sector-beta`

درخواست‌ها با حداکثر ۸ worker و فاصله حداقل ۰٫۱۲ ثانیه بین شروع درخواست‌ها اجرا می‌شوند. اگر API با وجود `limit=1` بیش از یک ردیف برگرداند، آن صندوق ذخیره نمی‌شود و همگام‌سازی با وضعیت ناقص گزارش می‌شود. در این مسیرها هیچ صفحه بعدی یا تاریخچه‌ای درخواست نمی‌شود و ورود بازه تاریخی نیز رد می‌شود.

## مواردی که در کد اصلاح شدند
- دریافت `assets` اکنون با شناسه صندوق‌های ثبت‌شده فیلتر می‌شود، نه با یک صفحه عمومی از همه دارایی‌ها. شناسه‌ها در بسته‌های ۵۰تایی ارسال می‌شوند.
- بازدهی زنده پیش از ذخیره، وجود شناسه در جدول `assets` را بررسی می‌کند تا کلید خارجی نامعتبر باعث شکست همگام‌سازی نشود.
- مسیرهای تاریخچه و زنده حباب و جریان نقدینگی جدا نگه داشته شده‌اند تا snapshot زنده با تاریخچه اشتباه نشود.
- درخواست‌های تاریخی با بازه تاریخ محدود و صفحه‌بندی کنترل‌شده اجرا می‌شوند.

## ابهام‌ها و موارد نیازمند تأیید ارائه‌دهنده
1. OpenAPI بخش `servers` و `securitySchemes` ندارد. آدرس HTTPS و نام headerهای احراز هویت باید از ارائه‌دهنده تأیید شوند.
2. هزینه اعتباری هر endpoint یا هر ردیف در OpenAPI وجود ندارد. بنابراین از روی این سند نمی‌توان مصرف دقیق اعتبار را پیش‌بینی کرد.
3. مسیر `/api/v2/account/usage` که درباره آن اطلاع داده شده، در فایل OpenAPI وجود ندارد.
4. در نمونه پاسخ دسته‌بندی‌ها، یک `category_id` با دو نام متفاوت دیده می‌شود. باید مشخص شود نمونه مستندات اشتباه است یا داده واقعی نیز همین وضعیت را دارد.
5. نگاشت `registration_number + fund_subunit` به `investats_id` برای NAV وب‌سایت هنوز اثبات نشده است.
6. سقف‌های 610 اعتبار در دقیقه و 6,441,600 اعتبار ماهانه، اطلاعات اعلام‌شده از سوی ارائه‌دهنده‌اند و در OpenAPI ثبت نشده‌اند.

## وضعیت تست و اتصال
- تست‌ها با پاسخ ساختگی و بدون اینترنت اجرا می‌شوند.
- در این ممیزی هیچ درخواست زنده‌ای به Investats ارسال نشده است.
- تا تأیید HTTPS، احراز هویت، هزینه endpointها و مسیر استعلام اعتبار، اجرای دریافت واقعی متوقف می‌ماند.
