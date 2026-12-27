-- IranFunds SQLite schema mapped to Investats API v2.
PRAGMA foreign_keys = ON;

-- General Investats asset directory. Includes funds and non-fund instruments.
CREATE TABLE IF NOT EXISTS assets (
    investats_id TEXT PRIMARY KEY,
    source TEXT,
    asset_type TEXT,
    symbol TEXT,
    name TEXT NOT NULL,
    last_seen_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_assets_symbol ON assets(symbol);
CREATE INDEX IF NOT EXISTS idx_assets_type ON assets(asset_type);

CREATE TABLE IF NOT EXISTS fund_categories (
    category_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    fund_count INTEGER
);

-- نام‌های جایگزین یک دسته‌بندی را بدون حذف نام اصلی نگه می‌داریم.
CREATE TABLE IF NOT EXISTS fund_category_names (
    category_id INTEGER NOT NULL REFERENCES fund_categories(category_id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    fund_count INTEGER,
    PRIMARY KEY (category_id, name)
);

CREATE TABLE IF NOT EXISTS funds (
    id INTEGER PRIMARY KEY,
    investats_id TEXT NOT NULL UNIQUE,
    symbol TEXT,
    name TEXT NOT NULL,
    category_id INTEGER REFERENCES fund_categories(category_id),
    category_name TEXT,
    manager TEXT,
    registration_number INTEGER,
    latest_aum REAL,
    active INTEGER NOT NULL DEFAULT 1,
    last_seen_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_funds_category ON funds(category_id);
CREATE INDEX IF NOT EXISTS idx_funds_symbol ON funds(symbol);

CREATE TABLE IF NOT EXISTS fund_metadata (
    fund_id INTEGER PRIMARY KEY REFERENCES funds(id) ON DELETE CASCADE,
    initiation_date TEXT,
    manager_registration_number TEXT,
    custodian TEXT,
    guarantor TEXT,
    auditor TEXT,
    website TEXT,
    fund_type_id INTEGER,
    codal_symbol TEXT
);

-- Website NAV uses registration_number + fund_subunit as its identity.
-- NULL fund_subunit from the API is normalized to the literal value 'none'.
CREATE TABLE IF NOT EXISTS fund_website_profiles (
    id INTEGER PRIMARY KEY,
    registration_number INTEGER NOT NULL,
    fund_subunit TEXT NOT NULL DEFAULT 'none',
    fund_name TEXT,
    ins_code TEXT,
    source_site TEXT,
    scraper_type TEXT,
    first_date TEXT,
    last_date TEXT,
    days INTEGER,
    fund_id INTEGER REFERENCES funds(id),
    UNIQUE(registration_number, fund_subunit)
);
CREATE INDEX IF NOT EXISTS idx_website_profiles_fund ON fund_website_profiles(fund_id);

CREATE TABLE IF NOT EXISTS fund_nav (
    profile_id INTEGER NOT NULL REFERENCES fund_website_profiles(id) ON DELETE CASCADE,
    nav_date TEXT NOT NULL,
    issuance_nav REAL,
    redemption_nav REAL,
    statistical_nav REAL,
    ordinary_unit_nav REAL,
    super_issuance_nav REAL,
    super_redemption_nav REAL,
    super_statistical_nav REAL,
    net_asset REAL,
    net_asset_ordinary REAL,
    net_asset_super REAL,
    units_total REAL,
    units_ordinary REAL,
    units_super REAL,
    units_subscribed_day REAL,
    units_redeemed_day REAL,
    units_subscribed_ordinary_day REAL,
    units_redeemed_ordinary_day REAL,
    units_subscribed_super_day REAL,
    units_redeemed_super_day REAL,
    investor_count REAL,
    leverage_ratio REAL,
    annualized_return_ordinary REAL,
    annualized_return_super REAL,
    annualized_return_fund REAL,
    PRIMARY KEY(profile_id, nav_date)
);

CREATE TABLE IF NOT EXISTS fund_aum (
    fund_id INTEGER NOT NULL REFERENCES funds(id) ON DELETE CASCADE,
    report_date TEXT NOT NULL,
    redemption_nav REAL,
    units REAL,
    aum REAL,
    aum_usd REAL,
    nav_return REAL,
    net_fund_flow REAL,
    PRIMARY KEY(fund_id, report_date)
);


CREATE TABLE IF NOT EXISTS fund_risk_metrics (
    fund_id INTEGER NOT NULL REFERENCES funds(id) ON DELETE CASCADE,
    metric_date TEXT NOT NULL,
    benchmark_type TEXT NOT NULL DEFAULT 'market',
    alpha_pct REAL,
    beta REAL,
    industry_id INTEGER,
    industry_name TEXT,
    PRIMARY KEY(fund_id, metric_date, benchmark_type)
);

CREATE TABLE IF NOT EXISTS fund_asset_allocations (
    fund_id INTEGER NOT NULL REFERENCES funds(id) ON DELETE CASCADE,
    report_date TEXT NOT NULL,
    stock_pct REAL,
    bond_pct REAL,
    deposit_pct REAL,
    cash_pct REAL,
    other_pct REAL,
    top5_pct REAL,
    PRIMARY KEY(fund_id, report_date)
);

CREATE TABLE IF NOT EXISTS fund_portfolio (
    id INTEGER PRIMARY KEY,
    fund_id INTEGER NOT NULL REFERENCES funds(id) ON DELETE CASCADE,
    report_date TEXT NOT NULL,
    publish_date TEXT,
    holding_key TEXT NOT NULL,
    holding TEXT,
    holding_symbol TEXT,
    holding_investats_id TEXT,
    holding_group TEXT,
    previous_quantity REAL,
    purchased_quantity REAL,
    purchase_cost REAL,
    sold_quantity REAL,
    sale_proceeds REAL,
    quantity REAL,
    market_price REAL,
    cost REAL,
    market_value REAL,
    weight REAL,
    UNIQUE(fund_id, report_date, holding_key)
);
CREATE INDEX IF NOT EXISTS idx_fund_portfolio_date ON fund_portfolio(fund_id, report_date);
CREATE INDEX IF NOT EXISTS idx_fund_portfolio_asset ON fund_portfolio(holding_investats_id);


CREATE TABLE IF NOT EXISTS fund_portfolio_turnover (
    fund_id INTEGER NOT NULL REFERENCES funds(id) ON DELETE CASCADE,
    report_date TEXT NOT NULL,
    publish_date TEXT,
    purchases REAL,
    sales REAL,
    net_purchases REAL,
    holdings INTEGER,
    holdings_bought INTEGER,
    holdings_sold INTEGER,
    portfolio_value REAL,
    turnover_pct REAL,
    gross_turnover_pct REAL,
    PRIMARY KEY(fund_id, report_date)
);


-- Daily individual-investor cash flow for any asset in the Investats directory.
CREATE TABLE IF NOT EXISTS asset_cash_flows (
    asset_id TEXT NOT NULL REFERENCES assets(investats_id) ON DELETE CASCADE,
    flow_date TEXT NOT NULL,
    buy_per_capita REAL,
    sell_per_capita REAL,
    individual_cash_flow REAL,
    individual_buy_value REAL,
    individual_sell_value REAL,
    PRIMARY KEY(asset_id, flow_date)
);
CREATE INDEX IF NOT EXISTS idx_asset_cash_flows_date ON asset_cash_flows(flow_date);

-- Fund-only convenience table retained for compatibility.

CREATE TABLE IF NOT EXISTS fund_price_bubbles (
    fund_id INTEGER NOT NULL REFERENCES funds(id) ON DELETE CASCADE,
    bubble_date TEXT NOT NULL,
    bubble_pct REAL,
    PRIMARY KEY(fund_id, bubble_date)
);

CREATE TABLE IF NOT EXISTS fund_metal_bubbles (
    fund_id INTEGER NOT NULL REFERENCES funds(id) ON DELETE CASCADE,
    bubble_date TEXT NOT NULL,
    metal_type TEXT NOT NULL,
    close REAL,
    redemption_nav REAL,
    coin_bubble REAL,
    bar_bubble REAL,
    silver_bubble REAL,
    coin_weight_pct REAL,
    bar_weight_pct REAL,
    silver_weight_pct REAL,
    price_bubble REAL,
    inherent_bubble REAL,
    total_bubble REAL,
    PRIMARY KEY(fund_id, bubble_date, metal_type)
);










CREATE TABLE IF NOT EXISTS trading_days (
    trade_date TEXT PRIMARY KEY
);

-- Compatibility table only. API response payloads are intentionally not stored.
CREATE TABLE IF NOT EXISTS api_raw_data (
    id INTEGER PRIMARY KEY,
    endpoint TEXT NOT NULL,
    query_params TEXT NOT NULL DEFAULT '',
    fetched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_raw_endpoint_date ON api_raw_data(endpoint, fetched_at);

CREATE TABLE IF NOT EXISTS api_sync_log (
    id INTEGER PRIMARY KEY,
    endpoint TEXT NOT NULL,
    started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    finished_at TEXT,
    status TEXT NOT NULL,
    rows_received INTEGER NOT NULL DEFAULT 0,
    credits_used INTEGER,
    error_message TEXT
);

-- بازه‌هایی که با موفقیت و به‌طور کامل دریافت شده‌اند
CREATE TABLE IF NOT EXISTS api_sync_coverage (
    endpoint TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    completed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(endpoint, start_date, end_date)
);


-- بازدهی تاریخی دارایی‌ها
CREATE TABLE IF NOT EXISTS asset_returns (
    asset_id TEXT NOT NULL REFERENCES assets(investats_id) ON DELETE CASCADE,
    return_date TEXT NOT NULL,
    close REAL,
    return_1d REAL,
    return_7d REAL,
    return_30d REAL,
    return_90d REAL,
    return_180d REAL,
    return_365d REAL,
    return_week REAL,
    return_month REAL,
    return_quarter REAL,
    return_six_month REAL,
    return_year REAL,
    PRIMARY KEY(asset_id, return_date)
);

-- آخرین تصویر بازدهی زنده هر دارایی
CREATE TABLE IF NOT EXISTS asset_returns_live (
    asset_id TEXT PRIMARY KEY REFERENCES assets(investats_id) ON DELETE CASCADE,
    updated_at TEXT,
    close REAL,
    return_1d REAL,
    return_week REAL,
    return_month REAL,
    return_quarter REAL,
    return_six_month REAL,
    return_year REAL
);


-- ارزش معاملات و کندل روزانه صندوق‌ها
CREATE TABLE IF NOT EXISTS asset_ohlcv (
    asset_id TEXT NOT NULL REFERENCES assets(investats_id) ON DELETE CASCADE,
    candle_date TEXT NOT NULL,
    interval TEXT NOT NULL DEFAULT '1d',
    open REAL,
    high REAL,
    low REAL,
    close REAL,
    final_price REAL,
    change_price REAL,
    volume REAL,
    volume_value REAL,
    transaction_count INTEGER,
    updated_at TEXT,
    PRIMARY KEY(asset_id, candle_date, interval)
);

-- آخرین تصویر جریان نقدینگی حقیقی هر صندوق
CREATE TABLE IF NOT EXISTS asset_cash_flows_live (
    asset_id TEXT PRIMARY KEY REFERENCES assets(investats_id) ON DELETE CASCADE,
    updated_at TEXT,
    flow_date TEXT,
    buy_per_capita REAL,
    sell_per_capita REAL,
    individual_cash_flow REAL,
    individual_buy_value REAL,
    individual_sell_value REAL
);


-- مشخصات ساده سرمایه‌گذار برای پیشنهاد سبد
CREATE TABLE IF NOT EXISTS investor_profiles (
    id INTEGER PRIMARY KEY,
    risk_level TEXT NOT NULL CHECK (
        risk_level IN ('conservative', 'moderate', 'growth', 'aggressive')
    ),
    investment_amount REAL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- هر بار پیشنهاد سبد یک رکورد مستقل دارد
CREATE TABLE IF NOT EXISTS recommendations (
    id INTEGER PRIMARY KEY,
    profile_id INTEGER NOT NULL REFERENCES investor_profiles(id),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    method_version TEXT NOT NULL DEFAULT '1'
);

-- صندوق‌های انتخاب‌شده در هر پیشنهاد
CREATE TABLE IF NOT EXISTS recommendation_items (
    recommendation_id INTEGER NOT NULL REFERENCES recommendations(id) ON DELETE CASCADE,
    fund_id INTEGER NOT NULL REFERENCES funds(id),
    rank INTEGER NOT NULL,
    score REAL NOT NULL,
    allocation_pct REAL,
    reason TEXT,
    PRIMARY KEY (recommendation_id, fund_id),
    UNIQUE (recommendation_id, rank)
);
CREATE INDEX IF NOT EXISTS idx_recommendations_profile
    ON recommendations(profile_id);
CREATE INDEX IF NOT EXISTS idx_recommendation_items_fund
    ON recommendation_items(fund_id);

-- نماهای آماده برای گزارش‌گیری و نمایش رابطه چند جدول
CREATE VIEW IF NOT EXISTS v_fund_overview AS
SELECT f.id AS fund_id, f.investats_id, f.symbol, f.name AS fund_name,
       f.category_name, f.manager, f.latest_aum,
       m.initiation_date, m.custodian, m.guarantor
FROM funds AS f
LEFT JOIN fund_metadata AS m ON m.fund_id = f.id
WHERE f.active = 1;

CREATE VIEW IF NOT EXISTS v_recommendation_details AS
SELECT r.id AS recommendation_id, r.created_at AS recommendation_date,
       r.method_version, p.risk_level, p.investment_amount,
       i.rank, i.score, i.allocation_pct, i.reason,
       f.id AS fund_id, f.symbol, f.name AS fund_name
FROM recommendations AS r
JOIN investor_profiles AS p ON p.id = r.profile_id
JOIN recommendation_items AS i ON i.recommendation_id = r.id
JOIN funds AS f ON f.id = i.fund_id;
