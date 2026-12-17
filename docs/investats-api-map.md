# Investats API v2 — Endpoint Map

This document maps the endpoints in the supplied OpenAPI 3.1 specification to the current IranFunds SQLite schema.

## Scope and evidence

- Source: the user-provided `openAPI.txt` (Investats API v2, version 1.0.0).
- The specification contains 110 paths and 243 component schemas.
- This is a specification-based mapping, not a live API verification. No endpoint response has yet been successfully fetched by IranFunds.
- The OpenAPI document does not declare a server URL, authentication scheme, global security requirement, per-endpoint credit cost, or the account-usage endpoint mentioned separately by the provider.
- The API provider must confirm the HTTPS base URL, authentication header names, usage endpoint, and credit cost before bulk ingestion.

## Identity rules

1. Use `investats_id` as the stable fund/asset key wherever the endpoint provides it. Do not join by ticker alone.
2. Fund website endpoints identify a profile using `registration_number + fund_subunit`. Normalize a null `fund_subunit` to the documented internal sentinel `none`. Map that profile to `funds.id` only when the relationship is verified.
3. Keep Gregorian ISO dates as the canonical stored date. Jalali date fields are display/source fields and should not become a second independent record.
4. Monthly Codal portfolio endpoints are not daily time series. Store the report date and publication date separately.
5. The Codal holding-company endpoint is not a fund portfolio endpoint. Do not ingest it into `fund_portfolio`.
6. The daily trailing-return endpoint publishes rolling return windows. It is not a substitute for a daily NAV price series.
7. `funds/aum.net_fund_flow` and `cash-flow/assets.individual_cash_flow` are different measures and must not be conflated.

## Endpoint-to-table map

### Core fund and asset directory

| Endpoint | Response fields (main) | Target table | Use |
|---|---|---|---|
| `GET /api/v2/assets` | `investats_id, source, asset_type, symbol, name` | `assets` | Master directory of funds, stocks, bonds, indices, FX/gold, crypto and other assets |
| `GET /api/v2/assets/{investats_id}` | `investats_id, source, asset_type, symbol, name` | `assets` | Lookup and refresh one asset by stable ID |

The asset directory is stored in the general `assets` table and is used to join portfolio holdings and asset cash flows. Non-fund assets remain separate from the `funds` table.

| Endpoint | Response fields (main) | Target table | Use |
|---|---|---|---|
| `GET /api/v2/funds/categories` | `category_id, name, funds` | `fund_categories` | Category reference data |
| `GET /api/v2/funds` | `investats_id, symbol, name, category, category_id, manager, aum, registration_number` | `funds` | Main fund directory and latest snapshot fields |
| `GET /api/v2/funds/metadata` | `investats_id, symbol, name, registration_number, category, category_id, initiation_date, manager, manager_registration_number, custodian, guarantor, auditor, website, fund_type_id, codal_symbol, aum` | `funds` + `fund_metadata` | Extended metadata, described by OpenAPI as exchange-traded-fund metadata |

### Website NAV and composition

| Endpoint | Response fields (main) | Target table | Use |
|---|---|---|---|
| `GET /api/v2/fund-websites/funds` | `registration_number, fund_subunit, fund_name, ins_code, source_site, scraper_type, first_date, last_date, days, composition_days` | `fund_website_profiles` | Discover coverage and profile identity |
| `GET /api/v2/fund-websites/nav` | `date, registration_number, fund_subunit, issuance_nav, redemption_nav, statistical_nav, ordinary_unit_nav, super_*_nav, net_asset*, units*, investor_count, leverage_ratio, annualized_return_*` | `fund_nav` via `fund_website_profiles` | Daily NAV history, units, investors and annualized returns |
| `GET /api/v2/fund-websites/asset-composition` | `date, registration_number, fund_subunit, portfolio_*_amount, portfolio_*_percentage, sum_percentage` | `fund_website_asset_composition` | Daily asset-class composition |
| `GET /api/v2/fund-websites/composition` | `date, registration_number, fund_subunit, composition_type, item_name, item_percentage, item_amount` | `fund_website_composition` | Detailed composition rows by item |

Coverage from `fund-websites/funds` must be checked before historical downloads. `first_date`, `last_date`, `days`, and `composition_days` describe source coverage. Do not assume every fund has complete NAV or composition history.

### Performance, size and risk

| Endpoint | Response fields (main) | Target table | Use |
|---|---|---|---|
| `GET /api/v2/funds/aum` | `date, investats_id, redemption_nav, units, aum, aum_usd, nav_return, net_fund_flow` | `fund_aum` | Daily fund size and net fund flow history |
| `GET /api/v2/funds/returns` | `date, investats_id, return_1d, return_7d, return_30d, return_90d, return_180d, return_365d, return_since_inception` | `fund_returns` | Published trailing returns |
| `GET /api/v2/funds/alpha-beta` | `date, investats_id, alpha_pct, beta` | `fund_risk_metrics` | Fund alpha and beta history |
| `GET /api/v2/funds/sector-beta` | `date, investats_id, alpha_pct, beta, industry, industry_id` | `fund_risk_metrics` | Sector-fund alpha/beta versus the industry index. Store `benchmark_type='industry'` and preserve industry ID/name. |

### Portfolio and holdings

| Endpoint | Response fields (main) | Target table | Use |
|---|---|---|---|
| `GET /api/v2/funds/asset-allocation` | `date, investats_id, stock_pct, bond_pct, deposit_pct, cash_pct, other_pct, top5_pct` | `fund_asset_allocations` | Daily high-level allocation |
| `GET /api/v2/funds/portfolio` | `date, investats_id, publish_date, holding, holding_symbol, holding_investats_id, holding_group, previous_quantity, purchased_quantity, purchase_cost, sold_quantity, sale_proceeds, quantity, market_price, cost, market_value, weight` | `fund_portfolio` | Monthly holdings snapshot and position changes |
| `GET /api/v2/funds/portfolio-trades` | `date, investats_id, publish_date, holding, holding_symbol, holding_investats_id, holding_group, purchased_quantity, purchase_cost, sold_quantity, sale_proceeds, net_purchase, quantity, weight` | `fund_portfolio_trades` | Monthly security-level purchases and sales |
| `GET /api/v2/funds/portfolio-turnover` | `date, investats_id, publish_date, purchases, sales, net_purchases, holdings, holdings_bought, holdings_sold, portfolio_value, turnover_pct, gross_turnover_pct` | `fund_portfolio_turnover` | Monthly turnover and activity |
| `GET /api/v2/funds/fof-category-weights` | `month, investats_id, category, category_id, value, weight` | `fund_fof_category_weights` | Monthly category exposure of fund-of-funds |
| `GET /api/v2/funds/metal-weights` | `investats_id, gold_coin_pct, gold_bar_pct, silver_pct` | `fund_metal_weights` | Latest metal mix from the latest Codal portfolio |
| `GET /api/v2/funds/sector-industries` | `investats_id, industry_id, industry` | `fund_sector_industries` | Industry tracked by sector funds |

**Important exclusion:** `GET /api/v2/codal/holdings/portfolio` is a holding-company Codal portfolio, not an investment-fund portfolio. Its rows must not be inserted into `fund_portfolio`. Its companion `/api/v2/codal/holdings/coverage` is coverage metadata for holding companies and is outside the current fund database scope.

### Flows, investors and specialist fund metrics

| Endpoint | Response fields (main) | Target table | Use |
|---|---|---|---|
| `GET /api/v2/cash-flow/assets` | `date, investats_id, symbol, buy_per_capita, sell_per_capita, individual_cash_flow, individual_buy_value, individual_sell_value` | `asset_cash_flows` | Daily individual investor flow for any asset in the asset directory |
| `GET /api/v2/cash-flow/assets/live` | Intraday asset flow fields | Not yet mapped to a durable daily table | Live snapshot only; avoid mixing intraday updates with daily history |
| `GET /api/v2/funds/investor-mix` | `date, investats_id, institutional_pct, individual_pct` | `fund_investor_mix` | Daily unit ownership split |
| `GET /api/v2/funds/price-bubble` and `/live` | `date, investats_id, bubble` | `fund_price_bubbles` | ETF price premium/discount versus NAV |
| `GET /api/v2/funds/gold-bubble` and `/live` | `date, investats_id, close, redemption_nav, gold_coin_bubble, gold_bar_bubble, coin_weight_pct, bar_weight_pct, price_bubble, inherent_bubble, total_bubble` | `fund_metal_bubbles` | Gold-fund bubble breakdown |
| `GET /api/v2/funds/silver-bubble` and `/live` | `date, investats_id, close, redemption_nav, silver_bar_bubble, silver_weight_pct, price_bubble, inherent_bubble, total_bubble` | `fund_metal_bubbles` | Silver-fund bubble breakdown |
| `GET /api/v2/funds/leverage` and `/live` | `date, investats_id, close, bubble, nominal_leverage_ratio, inherent_leverage_ratio, actual_leverage_ratio` | `fund_leverage` | Leveraged-fund ratios |
| `GET /api/v2/funds/leveraged-units` | `date, investats_id, base_* and leveraged_* NAV, units and net assets` | `fund_leveraged_units` | Separate base and leveraged unit classes |
| `GET /api/v2/funds/issuance-capacity` | `date, investats_id, invested_units, remained_units, issuance_capacity_pct` | `fund_issuance_capacity` | Remaining issuance capacity |
| `GET /api/v2/funds/fixed-income-reserve` | `date, investats_id, reserve` | `fund_fixed_income_reserve` | Fixed-income fund reserve |

The daily category and industry cash-flow endpoints (`/api/v2/cash-flow/fund-categories`, `/live`, `/api/v2/cash-flow/industries`, `/live`) are not fund-level records. They are excluded from the current fund tables unless a later feature explicitly needs category/industry aggregates.

### Calendar

| Endpoint | Response fields (main) | Target table | Use |
|---|---|---|---|
| `GET /api/v2/trading-days` | `date, date_jalali` | `trading_days` | Trading calendar for date alignment and missing-day checks |

## Current schema gaps and follow-up decisions

The current 30-table schema is a specification-based mapping. Live payload validation is still pending. The following items remain important:

1. **Fund-to-asset identity mapping needs validation.** Both directory records and fund records expose Investats identifiers, but actual response samples must confirm matching formats before relying on cross-table joins. `fund_portfolio.holding_investats_id` can join directly to `assets.investats_id` after the directory is populated.
2. **Asset cash flow is broader than funds.** The new `asset_cash_flows` table references `assets.investats_id`, so it can hold flows for stocks, funds and other listed assets. The older `fund_cash_flows` table remains for compatibility and should not receive duplicate copies from the new ingestion process.
3. **Sector beta response is specified.** `SectorBetaItem` contains `date`, `investats_id`, `alpha_pct`, `beta`, `industry`, and `industry_id`. It is alpha/beta versus the industry index. Store it separately from market-benchmark alpha/beta, using `benchmark_type='industry'`.
4. **Live endpoints are snapshots.** Do not append every intraday observation to daily-history tables without a timestamped live-observation design.
5. **Metal bubble shape differs by commodity.** Validate the exact gold and silver response fields and the meaning of the existing `metal_type` column with real payloads.
6. **Fund website profile mapping is not automatic.** Registration number and subunit identify website records. A verified mapping to `investats_id`/fund ID is required before joining website NAV or composition to registry records.
7. **Portfolio trade semantics.** The API has a `side` query parameter, but the listed TradeItem response includes purchased and sold quantities/values. Determine whether `side` filters records or changes payload shape before implementing parsing.
8. **Raw payload retention.** Store each successful page response in `api_raw_data` before transforming it. Record endpoint, normalized query parameters, row count, status and known credit usage in `api_sync_log`.

## Recommended ingestion order

### Phase 0 — connection and cost validation
- Obtain a confirmed HTTPS base URL and exact authentication header contract.
- Confirm the provider's account usage endpoint and verify that it does not consume credits.
- Obtain the credit cost for each endpoint or a reliable method to measure it.
- Do not send credentials to the currently supplied plain-HTTP URL.

### Phase 1 — small reference sync
1. `/api/v2/funds/categories`
2. `/api/v2/funds`
3. `/api/v2/funds/metadata`
4. `/api/v2/fund-websites/funds`
5. `/api/v2/trading-days`

Use small page sizes first. Save raw responses and compare actual JSON fields with the database columns.

### Phase 2 — essential comparison data
1. `/api/v2/funds/returns`
2. `/api/v2/funds/aum`
3. `/api/v2/fund-websites/nav`
4. `/api/v2/funds/alpha-beta`
5. `/api/v2/funds/asset-allocation`
6. `/api/v2/funds/price-bubble`

### Phase 3 — portfolio and investor analysis
1. `/api/v2/funds/portfolio`
2. `/api/v2/funds/portfolio-trades`
3. `/api/v2/funds/portfolio-turnover`
4. `/api/v2/funds/investor-mix`
5. `/api/v2/cash-flow/assets` after fund-only mapping is verified

### Phase 4 — category-specific features
Gold/silver bubbles, leverage, leveraged units, issuance capacity, fixed-income reserve, fund-of-funds weights, metal weights, sector industries, and website composition endpoints.

## Pagination and credit safeguards

- OpenAPI documents a default `limit=500`, maximum `limit=5000`, and `offset` pagination for the listed endpoints. Confirm each operation's parameters before using a generic client.
- Use bounded pagination and stop when the response metadata says there are no more rows. Do not assume every endpoint has identical response metadata.
- No automatic unbounded retry loop. Retry only transient failures with a small fixed limit.
- Backfill historical ranges in controlled date windows. Use incremental date ranges for later updates.
- Do not fetch both a full history and the same latest snapshot unnecessarily.
- Keep live endpoints separate from historical ingestion.
- Track credit use per endpoint when the provider exposes it. The OpenAPI specification itself does not state endpoint credit prices.

## Current implementation status

- ساختار دیتابیس: ۳۰ جدول در شاخه `setup/iranfunds-foundation`.
- نقشه endpointها: بر اساس فایل OpenAPI ارائه‌شده.
- اتصال زنده API و تطبیق با پاسخ واقعی: هنوز تأیید نشده است.
- آزمون‌های خودکار: در GitHub Actions اجرا می‌شوند. نتیجه نهایی هر مرحله در تاریخچه Actions ثبت می‌شود.
- هنوز هیچ داده‌ای به‌صورت زنده از API دریافت نشده و هیچ اعتباری مصرف نشده است.


## Reference-data sync implementation

The initial bounded loader is available at `scripts/sync_reference_data.py` and implemented in `src/iranfunds/sync.py`.

- Default run: one page of 100 rows for each of categories, funds and assets.
- Maximum page size: 5,000. Maximum configured pages per endpoint: 100.
- Each successful page is preserved in `api_raw_data`; each endpoint attempt is recorded in `api_sync_log`.
- A result is marked `partial` when more pages exist than the configured cap allows.
- Asset-type filters are sent only to `/api/v2/assets`.
- No credentials or live API calls are needed by the mocked synchronization tests.

### Category identity warning

The OpenAPI example for `/api/v2/funds/categories` shows two different category names sharing the same `category_id`. Since the current schema treats `category_id` as a primary key, the loader refuses to silently overwrite a conflicting name and records that endpoint as failed. This discrepancy must be checked against a real response with the provider before changing the category key design.


## دریافت تاریخچه صندوق‌ها

دو مسیر تاریخی به برنامه اضافه شده‌اند:

- `/api/v2/funds/aum`: اطلاعات روزانه ارزش دارایی‌ها، تعداد واحدها، NAV ابطال، بازده NAV و جریان خالص صندوق.
- `/api/v2/funds/returns`: بازده یک‌روزه تا یک‌ساله و بازده از آغاز فعالیت.

هر دو مسیر در OpenAPI دارای پارامترهای `start_date`، `end_date`، `limit` و `offset` و پاسخ صفحه‌بندی‌شده با `data` و `meta` هستند. تاریخ شروع و پایان در برنامه اجباری شده‌اند تا درخواست ناخواسته کل تاریخچه رخ ندهد.

### اجرای ساده

```bash
python scripts/sync_fund_history.py --kind aum --start-date 2026-01-01 --end-date 2026-01-31
python scripts/sync_fund_history.py --kind returns --start-date 2026-01-01 --end-date 2026-01-31
```

- در اجرای پیش‌فرض فقط یک صفحه ۱۰۰ ردیفی دریافت می‌شود.
- پاسخ خام هر صفحه در `api_raw_data` ذخیره می‌شود.
- رکوردهای تاریخچه با کلید صندوق و تاریخ ذخیره یا به‌روزرسانی می‌شوند، پس اجرای دوباره رکورد تکراری نمی‌سازد.
- اگر شناسه صندوق در جدول `funds` وجود نداشته باشد، آن ردیف ذخیره نمی‌شود و تعداد آن در خروجی با عنوان `unmatched` نمایش داده می‌شود.
- این دریافت باید بعد از تکمیل فهرست صندوق‌ها انجام شود.
- هزینه اعتباری این دو endpoint در OpenAPI مشخص نشده است. پیش از اتصال واقعی باید از ارائه‌دهنده استعلام شود.


## پیاده‌سازی همگام‌سازی NAV وب‌سایت صندوق‌ها

دو مرحله جداگانه در `src/iranfunds/sync.py` پیاده‌سازی شده‌اند:

1. `sync_fund_website_profiles` از `/api/v2/fund-websites/funds` فهرست پروفایل‌ها و پوشش تاریخچه را با صفحه‌بندی محدود ذخیره می‌کند.
2. `sync_fund_website_nav` از `/api/v2/fund-websites/nav` فقط در بازه تاریخ اجباری NAV را دریافت می‌کند و در `fund_nav` قرار می‌دهد.

- کلید هویت پروفایل `registration_number + fund_subunit` است. مقدار خالی یا null زیرواحد به `none` تبدیل می‌شود.
- اتصال خودکار پروفایل به جدول `funds` انجام نمی‌شود، چون شماره ثبت به‌تنهایی برای اثبات یکسان بودن صندوق و زیرواحد کافی نیست. تا زمان تأیید نگاشت، `fund_id` خالی می‌ماند.
- NAV با `profile_id + nav_date` ذخیره می‌شود. اجرای مجدد، همان روز را به‌روزرسانی می‌کند و ردیف تکراری نمی‌سازد.
- اگر پروفایل NAV در دیتابیس وجود نداشته باشد، ردیف ذخیره نمی‌شود و در خروجی `unmatched` شمرده می‌شود.
- هر صفحه خام در `api_raw_data` نگهداری و وضعیت اجرا در `api_sync_log` ثبت می‌شود.
- اجرای CLI:
  `python scripts/sync_fund_website_data.py --kind profiles`
  `python scripts/sync_fund_website_data.py --kind nav --start-date 2026-01-01 --end-date 2026-01-31`

این پیاده‌سازی فقط با پاسخ‌های ساختگی تست می‌شود تا زمان تأیید HTTPS و هزینه اعتباری توسط ارائه‌دهنده، هیچ درخواست زنده‌ای ارسال نشود.


## دریافت ترکیب دارایی و صنایع از وب‌سایت صندوق‌ها

دو endpoint زیر در برنامه پیاده‌سازی شده‌اند:

- `/api/v2/fund-websites/asset-composition`: ترکیب روزانه سهام، کالا و طلا، اوراق، سپرده، وجه نقد، سایر دارایی‌ها و واحد صندوق‌های دیگر. خروجی در جدول `fund_website_asset_composition` ذخیره می‌شود.
- `/api/v2/fund-websites/composition`: ردیف‌های جزئی ترکیب با نوع `asset` یا `industry`، نام قلم، درصد و مبلغ. خروجی در جدول `fund_website_composition` ذخیره می‌شود.

هر دو جدول از قبل در schema وجود داشتند. کلید یکتای ترکیب کلی `profile_id + report_date` و کلید یکتای ترکیب جزئی `profile_id + report_date + composition_type + item_name` است. در نتیجه اجرای دوباره، داده تکراری ایجاد نمی‌کند و مقدار موجود را به‌روزرسانی می‌کند.

- تاریخ شروع و پایان در برنامه اجباری است.
- صفحه‌بندی محدود است و مقدار پیش‌فرض فقط ۱۰۰ ردیف در یک صفحه است.
- نوع ترکیب جزئی را می‌توان با `composition_type=asset` یا `composition_type=industry` محدود کرد.
- پروفایل صندوق با شماره ثبت و زیرواحد پیدا می‌شود. هیچ اتصال حدسی به جدول اصلی صندوق‌ها انجام نمی‌شود.
- پاسخ خام هر صفحه در `api_raw_data` ذخیره و نتیجه اجرا در `api_sync_log` ثبت می‌شود.
- ردیف‌های بدون پروفایل یا کلیدهای ضروری در خروجی با `unmatched` گزارش می‌شوند.

### اجرای دستورها

```bash
python scripts/sync_fund_website_composition.py --kind asset --start-date 2026-01-01 --end-date 2026-01-31
python scripts/sync_fund_website_composition.py --kind detailed --start-date 2026-01-01 --end-date 2026-01-31
python scripts/sync_fund_website_composition.py --kind detailed --start-date 2026-01-01 --end-date 2026-01-31 --composition-type industry
```

این کد با پاسخ‌های ساختگی تست می‌شود. هنوز اتصال زنده انجام نشده و هزینه اعتباری endpointها باید از ارائه‌دهنده تأیید شود.


## دریافت ریسک و تخصیص دارایی صندوق‌ها

سه مسیر به برنامه اضافه شده‌اند:

- `/api/v2/funds/alpha-beta`: آلفای جنسن و بتای صندوق نسبت به شاخص بازار. داده در `fund_risk_metrics` با `benchmark_type='market'` ذخیره می‌شود.
- `/api/v2/funds/sector-beta`: آلفا و بتای صندوق بخشی نسبت به شاخص صنعت مربوط. داده در همان جدول ولی با `benchmark_type='industry'` و همراه `industry_id` و نام صنعت ذخیره می‌شود.
- `/api/v2/funds/asset-allocation`: درصد سهام، اوراق، سپرده، وجه نقد، سایر دارایی‌ها و وزن پنج دارایی بزرگ. داده در `fund_asset_allocations` ذخیره می‌شود.

هر سه مسیر تاریخچه روزانه هستند و در پیاده‌سازی، تاریخ شروع و پایان اجباری شده است. کلید یکتای داده ریسک `fund_id + metric_date + benchmark_type` و کلید یکتای تخصیص دارایی `fund_id + report_date` است. اجرای مجدد همان رکورد را به‌روزرسانی می‌کند.

شناسه `investats_id` هر ردیف باید در جدول `funds` موجود باشد. ردیف‌های بدون صندوق متناظر ذخیره نمی‌شوند و در خروجی با `unmatched` گزارش می‌شوند. هر پاسخ خام قبل از تبدیل در `api_raw_data` ذخیره می‌شود و وضعیت همگام‌سازی در `api_sync_log` ثبت می‌شود.

### اجرای دستورها

```bash
python scripts/sync_fund_metrics.py --kind alpha_beta --start-date 2026-01-01 --end-date 2026-01-31
python scripts/sync_fund_metrics.py --kind sector_beta --start-date 2026-01-01 --end-date 2026-01-31
python scripts/sync_fund_metrics.py --kind asset_allocation --start-date 2026-01-01 --end-date 2026-01-31
```

این سه مسیر با پاسخ‌های ساختگی تست می‌شوند. OpenAPI هزینه اعتباری هر endpoint را مشخص نمی‌کند و تا زمان تأیید HTTPS و هزینه درخواست‌ها، هیچ دریافت زنده‌ای انجام نمی‌شود.


## دریافت جریان پول حقیقی و ترکیب سرمایه‌گذاران

دو مسیر تاریخی برای تحلیل صندوق‌ها اضافه شده‌اند:

- `/api/v2/cash-flow/assets`: جریان روزانه پول حقیقی در سطح دارایی، شامل سرانه خرید و فروش، خالص جریان پول و ارزش خرید و فروش حقیقی. چون این endpoint برای همه انواع دارایی است، برنامه فقط شناسه‌هایی را درخواست می‌کند که هم در جدول `funds` و هم در دایرکتوری `assets` وجود دارند.
- `/api/v2/funds/investor-mix`: درصد واحدهای در اختیار سرمایه‌گذاران حقوقی و حقیقی هر صندوق در هر روز.

جریان پول در جدول عمومی `asset_cash_flows` با کلید `asset_id + flow_date` ذخیره می‌شود. ترکیب سرمایه‌گذاران در جدول `fund_investor_mix` با کلید `fund_id + report_date` قرار می‌گیرد. اجرای دوباره، رکورد موجود را به‌روزرسانی می‌کند.

- هر دو مسیر فقط برای بازه تاریخی مشخص‌شده درخواست می‌شوند.
- شناسه‌های صندوق در بسته‌های ۵۰تایی ارسال می‌شوند و صفحه‌بندی سقف دارد.
- اگر صندوقی در جدول `assets` نگاشت نشده باشد، درخواست برای آن انجام نمی‌شود. ردیف‌های بدون شناسه صندوق معتبر نیز ذخیره نمی‌شوند.
- پاسخ خام هر صفحه در `api_raw_data` ذخیره و نتیجه اجرا در `api_sync_log` ثبت می‌شود.
- مسیر زنده `/api/v2/cash-flow/assets/live` فعلاً عمداً پیاده‌سازی نشده است تا از دریافت مکرر snapshotهای لحظه‌ای و مصرف اعتبار نامشخص جلوگیری شود.
- هزینه اعتباری این endpointها در OpenAPI ذکر نشده است و باید پیش از اجرای واقعی از ارائه‌دهنده پرسیده شود.

### اجرای دستورها

```bash
python scripts/sync_fund_flow_data.py --kind cash_flow --start-date 2026-01-01 --end-date 2026-01-31
python scripts/sync_fund_flow_data.py --kind investor_mix --start-date 2026-01-01 --end-date 2026-01-31
```

هر دستور به‌صورت پیش‌فرض فقط یک صفحه ۱۰۰ ردیفی برای هر بسته شناسه دریافت می‌کند. ابتدا باید فهرست صندوق‌ها و دایرکتوری دارایی‌ها همگام شده باشند.


## دریافت پرتفوی و معاملات ماهانه صندوق‌ها

سه مسیر Codal برای پرتفوی صندوق‌ها در برنامه پیاده‌سازی شده‌اند:

- `/api/v2/funds/portfolio`: موجودی هر قلم در گزارش ماهانه، شامل مقدار قبلی، خرید، فروش، تعداد نهایی، قیمت، بهای تمام‌شده، ارزش بازار و وزن پرتفوی. مقصد: `fund_portfolio`.
- `/api/v2/funds/portfolio-trades`: جزئیات خرید و فروش هر قلم در گزارش ماهانه، شامل مقدار و ارزش خرید و فروش، خالص خرید، تعداد و وزن. مقصد: `fund_portfolio_trades`.
- `/api/v2/funds/portfolio-turnover`: جمع خرید و فروش، خالص خرید، تعداد دارایی‌ها، ارزش پرتفوی و نسبت گردش. مقصد: `fund_portfolio_turnover`.

هر سه مسیر با `investats_id` صندوق و بازه اجباری `start_date/end_date` درخواست می‌شوند. شناسه صندوق‌ها در بسته‌های ۵۰تایی فرستاده می‌شود و صفحه‌بندی محدود است.

### کلید یکتای اقلام پرتفوی

برای هر قلم، کلید به این ترتیب ساخته می‌شود: `holding_investats_id`، سپس `holding_symbol` و در نهایت نام `holding`. رکوردهای فاقد هر سه شناسه ذخیره نمی‌شوند. کلید یکتای اقلام `fund_id + report_date + holding_key` است. کلید یکتای گردش پرتفوی `fund_id + report_date` است.

تاریخ گزارش و تاریخ انتشار جداگانه ذخیره می‌شوند تا گزارش‌های ماهانه و انتشار مجدد آن‌ها قابل ردیابی باشند. پاسخ خام در `api_raw_data` و وضعیت همگام‌سازی در `api_sync_log` ثبت می‌شود. در صورت انتشار مجدد گزارش، مقدار همان تاریخ و قلم با اطلاعات تازه به‌روزرسانی می‌شود.

### اجرای دستورها

```bash
python scripts/sync_fund_portfolio.py --kind portfolio --start-date 2026-01-01 --end-date 2026-12-31
python scripts/sync_fund_portfolio.py --kind trades --start-date 2026-01-01 --end-date 2026-12-31
python scripts/sync_fund_portfolio.py --kind turnover --start-date 2026-01-01 --end-date 2026-12-31
```

این مسیرها با پاسخ‌های ساختگی تست می‌شوند. OpenAPI هزینه اعتباری آن‌ها را مشخص نمی‌کند و تا زمان تأیید HTTPS و هزینه درخواست‌ها، هیچ دریافت زنده‌ای انجام نمی‌شود. مسیر `/api/v2/codal/holdings/portfolio` مربوط به شرکت‌های هلدینگ است و عمداً در این جداول صندوق‌ها ذخیره نمی‌شود.


## داده‌های تخصصی صندوق‌های اهرمی، طلا، نقره و درآمد ثابت

این مسیرها به جداول تخصصی دیتابیس متصل شده‌اند:

- `/api/v2/funds/price-bubble`: حباب قیمت نسبت به NAV در جدول `fund_price_bubbles`.
- `/api/v2/funds/gold-bubble`: حباب سکه و شمش، وزن آن‌ها و حباب کل در `fund_metal_bubbles` با نوع `gold`.
- `/api/v2/funds/silver-bubble`: حباب شمش نقره و وزن آن در همان جدول با نوع `silver`.
- `/api/v2/funds/leverage`: قیمت، حباب و نسبت اهرمی اسمی، ذاتی و واقعی در `fund_leverage`.
- `/api/v2/funds/leveraged-units`: NAV و تعداد واحدهای عادی و اهرمی در `fund_leveraged_units`.
- `/api/v2/funds/issuance-capacity`: واحدهای صادرشده، ظرفیت باقی‌مانده و درصد ظرفیت در `fund_issuance_capacity`.
- `/api/v2/funds/fixed-income-reserve`: نسبت ذخیره صندوق درآمد ثابت در `fund_fixed_income_reserve`.
- `/api/v2/funds/metal-weights`: وزن سکه، شمش و نقره در آخرین پرتفوی کدال در `fund_metal_weights`.

### نکات مهم نگاشت

- حباب قیمت از فیلد API با نام `bubble` به ستون `bubble_pct` منتقل می‌شود.
- داده طلا و نقره در یک جدول ذخیره می‌شود، اما `metal_type` آن‌ها را جدا نگه می‌دارد. کلید یکتا شامل صندوق، تاریخ و نوع فلز است.
- `metal-weights` گزارش آخرین پرتفوی کدال است و در پاسخ آن تاریخ گزارش وجود ندارد. بنابراین به‌عنوان snapshot در جدول جدا ذخیره و زمان دریافت ثبت می‌شود.
- مسیرهای `/live` فعلاً فراخوانی نمی‌شوند. این مرحله فقط داده‌های تاریخ‌دار و snapshot آخرین پرتفوی را دریافت می‌کند.
- مسیرهای `gold-bubble` و `silver-bubble` از حباب خود فلز و حباب قیمت واحد صندوق تفکیک می‌کنند. حباب کل و حباب ذاتی از فیلدهای خود API ذخیره می‌شوند و دوباره محاسبه نمی‌شوند.
- همه شناسه‌های درخواست‌شده از فهرست صندوق‌های همگام‌شده می‌آیند. ردیف فاقد شناسه معتبر یا تاریخ لازم ذخیره نمی‌شود.
- پاسخ خام هر صفحه و وضعیت اجرا در جداول ثبت رویداد ذخیره می‌شوند.

### اجرای دستور

برای نمونه، دریافت داده اهرمی:

```bash
python scripts/sync_fund_special_data.py --kind leverage --start-date 2026-01-01 --end-date 2026-12-31
```

برای حباب صندوق‌های طلا:

```bash
python scripts/sync_fund_special_data.py --kind gold_bubble --start-date 2026-01-01 --end-date 2026-12-31
```

برای snapshot وزن فلزات در آخرین پرتفوی:

```bash
python scripts/sync_fund_special_data.py --kind metal_weights
```

هزینه اعتباری این مسیرها در OpenAPI اعلام نشده است. اجرای واقعی فقط پس از تأیید HTTPS، روش احراز هویت و هزینه endpointها مجاز است.
