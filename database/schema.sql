-- IranFunds relational database (SQLite)
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS fund_categories (
    id INTEGER PRIMARY KEY,
    investats_id TEXT UNIQUE,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS funds (
    id INTEGER PRIMARY KEY,
    investats_id TEXT NOT NULL UNIQUE,
    symbol TEXT,
    name TEXT NOT NULL,
    category_id INTEGER REFERENCES fund_categories(id),
    fund_type TEXT,
    is_etf INTEGER,
    active INTEGER DEFAULT 1,
    last_seen_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_funds_category ON funds(category_id);
CREATE INDEX IF NOT EXISTS idx_funds_symbol ON funds(symbol);

CREATE TABLE IF NOT EXISTS fund_nav (
    fund_id INTEGER NOT NULL REFERENCES funds(id),
    nav_date TEXT NOT NULL,
    nav REAL,
    PRIMARY KEY (fund_id, nav_date)
);

CREATE TABLE IF NOT EXISTS fund_returns (
    fund_id INTEGER NOT NULL REFERENCES funds(id),
    return_date TEXT NOT NULL,
    period TEXT NOT NULL,
    value REAL,
    PRIMARY KEY (fund_id, return_date, period)
);

CREATE TABLE IF NOT EXISTS fund_risk_metrics (
    fund_id INTEGER NOT NULL REFERENCES funds(id),
    metric_date TEXT NOT NULL,
    alpha REAL,
    beta REAL,
    PRIMARY KEY (fund_id, metric_date)
);

CREATE TABLE IF NOT EXISTS fund_aum (
    fund_id INTEGER NOT NULL REFERENCES funds(id),
    report_date TEXT NOT NULL,
    value REAL,
    PRIMARY KEY (fund_id, report_date)
);

CREATE TABLE IF NOT EXISTS fund_asset_allocations (
    fund_id INTEGER NOT NULL REFERENCES funds(id),
    report_date TEXT NOT NULL,
    asset_class TEXT NOT NULL,
    weight REAL,
    PRIMARY KEY (fund_id, report_date, asset_class)
);

CREATE TABLE IF NOT EXISTS fund_portfolio (
    fund_id INTEGER NOT NULL REFERENCES funds(id),
    report_date TEXT NOT NULL,
    asset_symbol TEXT NOT NULL,
    asset_name TEXT,
    weight REAL,
    value REAL,
    PRIMARY KEY (fund_id, report_date, asset_symbol)
);

CREATE TABLE IF NOT EXISTS fund_cash_flows (
    fund_id INTEGER NOT NULL REFERENCES funds(id),
    flow_date TEXT NOT NULL,
    investor_type TEXT,
    net_flow REAL,
    PRIMARY KEY (fund_id, flow_date, investor_type)
);

CREATE TABLE IF NOT EXISTS fund_price_bubbles (
    fund_id INTEGER NOT NULL REFERENCES funds(id),
    bubble_date TEXT NOT NULL,
    price REAL,
    nav REAL,
    bubble_percent REAL,
    PRIMARY KEY (fund_id, bubble_date)
);

-- Keep the original API response for traceability and fields not yet modeled.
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
    rows_received INTEGER DEFAULT 0,
    credits_used INTEGER,
    error_message TEXT
);
