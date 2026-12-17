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
    name TEXT NOT NULL UNIQUE,
    fund_count INTEGER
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
    composition_days INTEGER,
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

CREATE TABLE IF NOT EXISTS fund_returns (
    fund_id INTEGER NOT NULL REFERENCES funds(id) ON DELETE CASCADE,
    return_date TEXT NOT NULL,
    return_1d REAL,
    return_7d REAL,
    return_30d REAL,
    return_90d REAL,
    return_180d REAL,
    return_365d REAL,
    return_since_inception REAL,
    PRIMARY KEY(fund_id, return_date)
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

CREATE TABLE IF NOT EXISTS fund_portfolio_trades (
    id INTEGER PRIMARY KEY,
    fund_id INTEGER NOT NULL REFERENCES funds(id) ON DELETE CASCADE,
    report_date TEXT NOT NULL,
    publish_date TEXT,
    holding_key TEXT NOT NULL,
    holding TEXT,
    holding_symbol TEXT,
    holding_investats_id TEXT,
    holding_group TEXT,
    purchased_quantity REAL,
    purchase_cost REAL,
    sold_quantity REAL,
    sale_proceeds REAL,
    net_purchase REAL,
    quantity REAL,
    weight REAL,
    UNIQUE(fund_id, report_date, holding_key)
);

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

CREATE TABLE IF NOT EXISTS fund_cash_flows (
    fund_id INTEGER NOT NULL REFERENCES funds(id) ON DELETE CASCADE,
    flow_date TEXT NOT NULL,
    buy_per_capita REAL,
    sell_per_capita REAL,
    individual_cash_flow REAL,
    individual_buy_value REAL,
    individual_sell_value REAL,
    PRIMARY KEY(fund_id, flow_date)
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
-- New ingestion should write the general asset_cash_flows table.
CREATE TABLE IF NOT EXISTS fund_investor_mix (
    fund_id INTEGER NOT NULL REFERENCES funds(id) ON DELETE CASCADE,
    report_date TEXT NOT NULL,
    institutional_pct REAL,
    individual_pct REAL,
    PRIMARY KEY(fund_id, report_date)
);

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

CREATE TABLE IF NOT EXISTS fund_leverage (
    fund_id INTEGER NOT NULL REFERENCES funds(id) ON DELETE CASCADE,
    report_date TEXT NOT NULL,
    close REAL,
    bubble_pct REAL,
    nominal_leverage_ratio REAL,
    inherent_leverage_ratio REAL,
    actual_leverage_ratio REAL,
    PRIMARY KEY(fund_id, report_date)
);

CREATE TABLE IF NOT EXISTS fund_leveraged_units (
    fund_id INTEGER NOT NULL REFERENCES funds(id) ON DELETE CASCADE,
    report_date TEXT NOT NULL,
    base_redemption_nav REAL,
    base_units REAL,
    base_net_assets REAL,
    leveraged_redemption_nav REAL,
    leveraged_subscription_nav REAL,
    leveraged_units REAL,
    leveraged_net_assets REAL,
    PRIMARY KEY(fund_id, report_date)
);

CREATE TABLE IF NOT EXISTS fund_issuance_capacity (
    fund_id INTEGER NOT NULL REFERENCES funds(id) ON DELETE CASCADE,
    report_date TEXT NOT NULL,
    invested_units REAL,
    remained_units REAL,
    issuance_capacity_pct REAL,
    PRIMARY KEY(fund_id, report_date)
);

CREATE TABLE IF NOT EXISTS fund_fixed_income_reserve (
    fund_id INTEGER NOT NULL REFERENCES funds(id) ON DELETE CASCADE,
    report_date TEXT NOT NULL,
    reserve REAL,
    PRIMARY KEY(fund_id, report_date)
);

CREATE TABLE IF NOT EXISTS fund_fof_category_weights (
    fund_id INTEGER NOT NULL REFERENCES funds(id) ON DELETE CASCADE,
    report_month TEXT NOT NULL,
    category_id INTEGER,
    category_key TEXT NOT NULL,
    category_name TEXT,
    value REAL,
    weight REAL,
    PRIMARY KEY(fund_id, report_month, category_key)
);

CREATE TABLE IF NOT EXISTS fund_metal_weights (
    fund_id INTEGER PRIMARY KEY REFERENCES funds(id) ON DELETE CASCADE,
    gold_coin_pct REAL,
    gold_bar_pct REAL,
    silver_pct REAL,
    fetched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS fund_sector_industries (
    fund_id INTEGER PRIMARY KEY REFERENCES funds(id) ON DELETE CASCADE,
    industry_id INTEGER,
    industry_name TEXT
);

CREATE TABLE IF NOT EXISTS fund_website_asset_composition (
    profile_id INTEGER NOT NULL REFERENCES fund_website_profiles(id) ON DELETE CASCADE,
    report_date TEXT NOT NULL,
    portfolio_top_five_amount REAL,
    portfolio_top_five_percentage REAL,
    portfolio_other_stock_amount REAL,
    portfolio_other_stock_percentage REAL,
    portfolio_stock_amount REAL,
    portfolio_stock_percentage REAL,
    portfolio_commodity_amount REAL,
    portfolio_commodity_percentage REAL,
    portfolio_bond_amount REAL,
    portfolio_bond_percentage REAL,
    portfolio_deposit_amount REAL,
    portfolio_deposit_percentage REAL,
    portfolio_cash_amount REAL,
    portfolio_cash_percentage REAL,
    portfolio_other_amount REAL,
    portfolio_other_percentage REAL,
    portfolio_fund_unit_amount REAL,
    portfolio_fund_unit_percentage REAL,
    sum_percentage REAL,
    PRIMARY KEY(profile_id, report_date)
);

CREATE TABLE IF NOT EXISTS fund_website_composition (
    profile_id INTEGER NOT NULL REFERENCES fund_website_profiles(id) ON DELETE CASCADE,
    report_date TEXT NOT NULL,
    composition_type TEXT NOT NULL,
    item_name TEXT NOT NULL,
    item_percentage REAL,
    item_amount REAL,
    PRIMARY KEY(profile_id, report_date, composition_type, item_name)
);

CREATE TABLE IF NOT EXISTS trading_days (
    trade_date TEXT PRIMARY KEY
);

-- Raw responses preserve source fields and allow safe reprocessing.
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
