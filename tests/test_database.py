from iranfunds.database import initialize, connect


def test_database_schema_creates_tables(tmp_path, monkeypatch):
    import iranfunds.database as database
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    initialize()

    with connect() as db:
        names = {row[0] for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
        assert {
            "assets", "asset_cash_flows", "funds", "fund_categories", "fund_category_names", "fund_metadata",
            "fund_website_profiles", "fund_nav", "fund_aum", "fund_risk_metrics",
            "fund_asset_allocations", "fund_portfolio", "fund_portfolio_turnover",
            "fund_price_bubbles", "fund_metal_bubbles", "trading_days",
            "api_raw_data", "api_sync_log", "asset_returns", "asset_returns_live",
            "asset_ohlcv", "asset_cash_flows_live",
        } <= names

        asset_columns = {row[1] for row in db.execute("PRAGMA table_info(assets)")}
        assert {"investats_id", "asset_type", "symbol", "name"} <= asset_columns

        flow_columns = {row[1] for row in db.execute("PRAGMA table_info(asset_cash_flows)")}
        assert {"asset_id", "flow_date", "individual_cash_flow"} <= flow_columns

        nav_columns = {row[1] for row in db.execute("PRAGMA table_info(fund_nav)")}
        assert {"issuance_nav", "redemption_nav", "statistical_nav"} <= nav_columns

        portfolio_columns = {
            row[1] for row in db.execute("PRAGMA table_info(fund_portfolio)")
        }
        assert {"holding_investats_id", "purchase_cost", "sale_proceeds"} <= portfolio_columns

        assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1

def test_database_reporting_views_and_relationships(tmp_path, monkeypatch):
    import iranfunds.database as database

    monkeypatch.setattr(database, "DB_PATH", tmp_path / "reporting.db")
    initialize()

    with connect() as db:
        db.execute("INSERT INTO fund_categories (category_id, name) VALUES (1, 'سهامی')")
        db.execute(
            """INSERT INTO funds (id, investats_id, symbol, name, category_id,
               category_name, manager) VALUES (1, 'asset-1', 'TEST', 'صندوق آزمایشی',
               1, 'سهامی', 'مدیر آزمایشی')"""
        )
        db.execute("INSERT INTO fund_metadata (fund_id, custodian) VALUES (1, 'متولی آزمایشی')")
        db.execute(
            "INSERT INTO investor_profiles (id, risk_level, investment_amount) VALUES (1, 'moderate', 1000000)"
        )
        db.execute("INSERT INTO recommendations (id, profile_id) VALUES (1, 1)")
        db.execute(
            """INSERT INTO recommendation_items
               (recommendation_id, fund_id, rank, score, allocation_pct)
               VALUES (1, 1, 1, 85, 40)"""
        )

        fund = db.execute(
            "SELECT fund_name, category_name, custodian FROM v_fund_overview"
        ).fetchone()
        assert fund == ("صندوق آزمایشی", "سهامی", "متولی آزمایشی")

        recommendation = db.execute(
            """SELECT risk_level, investment_amount, symbol, score, allocation_pct
               FROM v_recommendation_details"""
        ).fetchone()
        assert recommendation == ("moderate", 1000000.0, "TEST", 85.0, 40.0)

        assert db.execute("SELECT COUNT(*) FROM funds").fetchone()[0] == 1

    # اجرای دوباره initialize نباید ساختار یا داده‌های قبلی را حذف کند.
    initialize()
    with connect() as db:
        assert db.execute("SELECT COUNT(*) FROM funds").fetchone()[0] == 1
