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
            "assets", "asset_cash_flows", "funds", "fund_categories", "fund_metadata", "fund_website_profiles",
            "fund_nav", "fund_aum", "fund_returns", "fund_risk_metrics",
            "fund_asset_allocations", "fund_portfolio", "fund_portfolio_trades",
            "fund_portfolio_turnover", "fund_cash_flows", "fund_investor_mix",
            "fund_price_bubbles", "fund_metal_bubbles", "fund_leverage",
            "fund_leveraged_units", "fund_issuance_capacity",
            "fund_fixed_income_reserve", "fund_fof_category_weights",
            "fund_metal_weights", "fund_sector_industries",
            "fund_website_asset_composition", "fund_website_composition",
            "trading_days", "api_raw_data", "api_sync_log",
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
