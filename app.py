"""داشبورد ساده صندوق‌های سرمایه‌گذاری ایران."""

import sqlite3
from pathlib import Path

import pandas as pd
import streamlit as st


DB_PATH = Path("data/iranfunds.db")


# اطلاعات صندوق و آخرین بازدهی آن را از دیتابیس می‌خواند.
@st.cache_data
def load_funds():
    if not DB_PATH.exists():
        return pd.DataFrame()

    with sqlite3.connect(f"file:{DB_PATH.resolve()}?mode=ro", uri=True) as db:
        return pd.read_sql_query(
            """
            SELECT
                f.id, f.investats_id, f.symbol, f.name, f.category_name,
                f.manager, f.latest_aum,
                meta.initiation_date, meta.custodian, meta.guarantor, meta.auditor,
                turnover.turnover_pct, turnover.gross_turnover_pct,
                turnover.purchases, turnover.sales, turnover.net_purchases,
                portfolio.holding_count, portfolio.portfolio_weight,
                metal.total_bubble AS metal_total_bubble,
                flow.individual_cash_flow, flow.individual_buy_value, flow.individual_sell_value,
                COALESCE(l.return_1d * 100, h.return_1d) AS return_1d,
                COALESCE(l.return_week, h.return_week, h.return_7d) AS return_week,
                COALESCE(l.return_month, h.return_month, h.return_30d) AS return_month,
                COALESCE(l.return_quarter, h.return_quarter, h.return_90d) AS return_quarter,
                COALESCE(l.return_six_month, h.return_six_month, h.return_180d) AS return_six_month,
                COALESCE(l.return_year, h.return_year, h.return_365d) AS return_year,
                l.updated_at AS live_updated_at,
                h.return_date AS history_date,
                risk.alpha_pct AS alpha_pct,
                risk.beta AS beta,
                sector.beta AS sector_beta,
                alloc.stock_pct AS stock_pct,
                alloc.bond_pct AS bond_pct,
                alloc.deposit_pct AS deposit_pct,
                alloc.cash_pct AS cash_pct,
                alloc.other_pct AS other_pct,
                alloc.top5_pct AS top5_pct,
                aum.aum AS reported_aum,
                aum.net_fund_flow AS net_fund_flow,
                bubble.bubble_pct AS price_bubble_pct
            FROM funds f
            LEFT JOIN asset_returns_live l ON l.asset_id = f.investats_id
            LEFT JOIN fund_metadata meta ON meta.fund_id = f.id
            LEFT JOIN (
                SELECT t.* FROM fund_portfolio_turnover t
                JOIN (SELECT fund_id, MAX(report_date) AS last_date FROM fund_portfolio_turnover GROUP BY fund_id) x
                ON x.fund_id = t.fund_id AND x.last_date = t.report_date
            ) turnover ON turnover.fund_id = f.id
            LEFT JOIN (
                SELECT p.fund_id, COUNT(*) AS holding_count, SUM(p.weight) AS portfolio_weight
                FROM fund_portfolio p
                JOIN (SELECT fund_id, MAX(report_date) AS last_date FROM fund_portfolio GROUP BY fund_id) x
                ON x.fund_id = p.fund_id AND x.last_date = p.report_date
                GROUP BY p.fund_id
            ) portfolio ON portfolio.fund_id = f.id
            LEFT JOIN (
                SELECT m.* FROM fund_metal_bubbles m
                JOIN (SELECT fund_id, MAX(bubble_date) AS last_date FROM fund_metal_bubbles GROUP BY fund_id) x
                ON x.fund_id = m.fund_id AND x.last_date = m.bubble_date
            ) metal ON metal.fund_id = f.id
            LEFT JOIN asset_cash_flows_live flow ON flow.asset_id = f.investats_id
            LEFT JOIN (
                SELECT r.*
                FROM asset_returns r
                JOIN (
                    SELECT asset_id, MAX(return_date) AS last_date
                    FROM asset_returns
                    GROUP BY asset_id
                ) last_r
                ON last_r.asset_id = r.asset_id
                AND last_r.last_date = r.return_date
            ) h ON h.asset_id = f.investats_id
            LEFT JOIN (
                SELECT m.* FROM fund_risk_metrics m
                JOIN (
                    SELECT fund_id, MAX(metric_date) AS last_date
                    FROM fund_risk_metrics
                    WHERE benchmark_type = 'market'
                    GROUP BY fund_id
                ) x ON x.fund_id = m.fund_id AND x.last_date = m.metric_date
                WHERE m.benchmark_type = 'market'
            ) risk ON risk.fund_id = f.id
            LEFT JOIN (
                SELECT m.* FROM fund_risk_metrics m
                JOIN (
                    SELECT fund_id, MAX(metric_date) AS last_date
                    FROM fund_risk_metrics
                    WHERE benchmark_type = 'industry'
                    GROUP BY fund_id
                ) x ON x.fund_id = m.fund_id AND x.last_date = m.metric_date
                WHERE m.benchmark_type = 'industry'
            ) sector ON sector.fund_id = f.id
            LEFT JOIN (
                SELECT a.* FROM fund_asset_allocations a
                JOIN (
                    SELECT fund_id, MAX(report_date) AS last_date
                    FROM fund_asset_allocations GROUP BY fund_id
                ) x ON x.fund_id = a.fund_id AND x.last_date = a.report_date
            ) alloc ON alloc.fund_id = f.id
            LEFT JOIN (
                SELECT b.* FROM fund_price_bubbles b
                JOIN (
                    SELECT fund_id, MAX(bubble_date) AS last_date
                    FROM fund_price_bubbles GROUP BY fund_id
                ) x ON x.fund_id = b.fund_id AND x.last_date = b.bubble_date
            ) bubble ON bubble.fund_id = f.id
            LEFT JOIN (
                SELECT a.* FROM fund_aum a
                JOIN (
                    SELECT fund_id, MAX(report_date) AS last_date
                    FROM fund_aum GROUP BY fund_id
                ) x ON x.fund_id = a.fund_id AND x.last_date = a.report_date
            ) aum ON aum.fund_id = f.id
            WHERE f.active = 1
            ORDER BY f.name
            """,
            db,
        )


st.set_page_config(
    page_title="ایران‌فاندز | تحلیل صندوق‌های سرمایه‌گذاری",
    page_icon="📊",
    layout="wide",
)

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Vazirmatn:wght@400;500;600;700;800&display=swap');
    html, body, [class*="css"] { font-family: Vazirmatn, sans-serif; }
    [data-testid="stAppViewContainer"] { direction: rtl; }
    .block-container { max-width: 1350px; padding-top: 2rem; }
    .hero {
        padding: 28px 30px; border-radius: 20px; color: white;
        background: linear-gradient(115deg, #172b50, #245b78);
        margin-bottom: 22px;
    }
    .hero h1 { color: white; font-size: 30px; font-weight: 800; }
    .hero p { color: #dceaf5; margin-bottom: 0; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="hero">
      <h1>ایران‌فاندز</h1>
      <p>سامانه تحلیل، مقایسه و انتخاب صندوق‌های سرمایه‌گذاری ایران</p>
    </div>
    """,
    unsafe_allow_html=True,
)

funds = load_funds()

if funds.empty:
    st.info("اطلاعات صندوق‌ها هنوز در دیتابیس ثبت نشده است.")
    st.caption("اطلاعات این سامانه فقط از Investats API دریافت می‌شود.")
    st.stop()

st.subheader("نمای کلی اطلاعات")
col1, col2, col3, col4 = st.columns(4)
col1.metric("تعداد صندوق‌ها", f"{len(funds):,}")
col2.metric("تعداد دسته‌ها", f"{funds['category_name'].nunique():,}")
col3.metric("دارای بازدهی زنده", f"{funds['live_updated_at'].notna().sum():,}")
col4.metric("دارای سابقه بازدهی", f"{funds['history_date'].notna().sum():,}")

st.caption("بازدهی و ترکیب دارایی به درصد هستند. آلفا و بتا طبق مقدار خام API نمایش داده می‌شوند.")

tab_list, tab_compare = st.tabs(["فهرست و جست‌وجو", "مقایسه صندوق‌ها"])

return_columns = {
    "return_1d": "۱ روز",
    "return_week": "۱ هفته",
    "return_month": "۱ ماه",
    "return_quarter": "۳ ماه",
    "return_six_month": "۶ ماه",
    "return_year": "۱ سال",
    "alpha_pct": "آلفا",
    "beta": "بتا",
    "sector_beta": "بتای صنعت",
    "stock_pct": "سهام ٪",
    "bond_pct": "اوراق ٪",
    "deposit_pct": "سپرده ٪",
    "cash_pct": "وجه نقد ٪",
    "other_pct": "سایر ٪",
    "reported_aum": "ارزش دارایی",
    "net_fund_flow": "جریان خالص پول",
}


def show_table(data):
    columns = [
        "symbol", "name", "category_name", "return_1d", "return_week",
        "return_month", "return_quarter", "return_six_month", "return_year",
        "alpha_pct", "beta", "sector_beta", "stock_pct", "bond_pct",
        "deposit_pct", "cash_pct", "other_pct", "reported_aum", "net_fund_flow",
        "price_bubble_pct",
    ]
    config = {
        "symbol": "نماد",
        "name": "نام صندوق",
        "category_name": "دسته‌بندی",
    }
    for key, title in return_columns.items():
        fmt = "%.2f" if key in ("alpha_pct", "beta", "sector_beta") else "%.2f%%"
        if key in ("reported_aum", "net_fund_flow"):
            fmt = "%,.0f"
        config[key] = st.column_config.NumberColumn(title, format=fmt)
    st.dataframe(
        data[columns],
        use_container_width=True,
        hide_index=True,
        column_config=config,
    )


with tab_list:
    st.subheader("جست‌وجو در صندوق‌ها")
    search = st.text_input("نام یا نماد صندوق را وارد کنید")
    categories = sorted(funds["category_name"].dropna().unique().tolist())
    selected_category = st.selectbox("دسته‌بندی", ["همه دسته‌ها"] + categories)

    filtered = funds.copy()
    if search.strip():
        mask = (
            filtered["name"].fillna("").str.contains(search, case=False)
            | filtered["symbol"].fillna("").str.contains(search, case=False)
        )
        filtered = filtered[mask]
    if selected_category != "همه دسته‌ها":
        filtered = filtered[filtered["category_name"] == selected_category]

    st.caption(f"{len(filtered):,} صندوق پیدا شد")
    show_table(filtered)


with tab_compare:
    st.subheader("مقایسه جامع صندوق‌ها")
    st.caption("یک تا چهار صندوق را انتخاب کنید. معیارها بر اساس تمام اطلاعات ثبت‌شده در پایگاه داده نمایش داده می‌شوند.")
    options = {f"{r['name']} ({r['symbol'] or 'بدون نماد'})": r["id"] for _, r in funds.iterrows()}
    selected = st.multiselect("انتخاب صندوق‌ها", list(options), max_selections=4, key="compare_funds")

    if not selected:
        st.info("برای شروع، حداقل یک صندوق انتخاب کنید.")
    else:
        ids = [options[x] for x in selected]
        data = funds[funds["id"].isin(ids)].copy()

        # تاریخچه قیمت را فقط برای محاسبه ریسک صندوق‌های انتخاب‌شده می‌خوانیم.
        marks = ",".join("?" for _ in ids)
        with sqlite3.connect(f"file:{DB_PATH.resolve()}?mode=ro", uri=True) as db:
            history = pd.read_sql_query(
                f"""SELECT asset_id, return_date, close, return_1d
                    FROM asset_returns WHERE asset_id IN
                    (SELECT investats_id FROM funds WHERE id IN ({marks}))
                    ORDER BY asset_id, return_date""", db, params=ids)

        volatility, drawdown = {}, {}
        for _, fund in data.iterrows():
            h = history[history["asset_id"] == fund["investats_id"]]
            daily = pd.to_numeric(h["return_1d"], errors="coerce").dropna()
            prices = pd.to_numeric(h["close"], errors="coerce").dropna()
            volatility[fund["id"]] = daily.std() if len(daily) >= 5 else None
            drawdown[fund["id"]] = ((prices / prices.cummax() - 1).min() * 100) if len(prices) >= 5 else None

        # امتیاز هر صندوق با وزن‌های مدل چندمعیاره و در مقایسه با کل صندوق‌ها محاسبه می‌شود.
        risk_label = st.selectbox("سطح ریسک برای محاسبه امتیاز", ["محافظه‌کار", "متوسط", "رشدگرا", "ریسک‌پذیر"], index=1)
        beta_target = {"محافظه‌کار": 0.5, "متوسط": 0.8, "رشدگرا": 1.0, "ریسک‌پذیر": 1.2}[risk_label]
        stock_target, fixed_target = {"محافظه‌کار": (10,80), "متوسط": (35,55), "رشدگرا": (65,25), "ریسک‌پذیر": (80,10)}[risk_label]
        base = funds.set_index("id")
        total = pd.Series(0.0, index=base.index)
        weights = pd.Series(0.0, index=base.index)

        def add_factor(values, weight, higher=True):
            values = pd.to_numeric(values, errors="coerce")
            ranked = values.rank(pct=True) * 100 if higher else values.rank(ascending=False, pct=True) * 100
            total.loc[ranked.notna()] += ranked.dropna() * weight
            weights.loc[ranked.notna()] += weight

        ret_score = pd.Series(0.0, index=base.index)
        ret_weight = pd.Series(0.0, index=base.index)
        for key, weight in {"return_year":.35,"return_six_month":.30,"return_quarter":.20,"return_month":.15}.items():
            ranked = pd.to_numeric(base[key], errors="coerce").rank(pct=True) * 100
            ret_score.loc[ranked.notna()] += ranked.dropna() * weight
            ret_weight.loc[ranked.notna()] += weight
        add_factor(ret_score / ret_weight.replace(0, float("nan")), 25)

        # برای امتیاز ریسک، تاریخچه همه صندوق‌ها از همان دیتابیس خوانده می‌شود.
        all_ids = funds["investats_id"].dropna().unique().tolist()
        all_marks = ",".join("?" for _ in all_ids)
        with sqlite3.connect(f"file:{DB_PATH.resolve()}?mode=ro", uri=True) as db:
            all_history = pd.read_sql_query(
                f"SELECT asset_id, return_1d, close FROM asset_returns WHERE asset_id IN ({all_marks})",
                db, params=all_ids)
        all_vol, all_dd = {}, {}
        for _, fund in funds.iterrows():
            h = all_history[all_history["asset_id"] == fund["investats_id"]]
            daily = pd.to_numeric(h["return_1d"], errors="coerce").dropna()
            prices = pd.to_numeric(h["close"], errors="coerce").dropna()
            all_vol[fund["id"]] = daily.std() if len(daily) >= 5 else None
            all_dd[fund["id"]] = ((prices / prices.cummax() - 1).min() * 100) if len(prices) >= 5 else None
        add_factor(pd.Series(all_vol), 15, False)
        add_factor(pd.Series(all_dd), 10, False)
        add_factor(base["alpha_pct"], 10)
        beta = pd.to_numeric(base["beta"], errors="coerce").where(pd.to_numeric(base["beta"], errors="coerce").abs() <= 3)
        add_factor((100 - (beta - beta_target).abs() * 50).clip(0,100), 10)
        aum = pd.to_numeric(base["reported_aum"], errors="coerce")
        add_factor(aum.clip(lower=0).apply(lambda x: __import__("math").log1p(x)), 10)
        stock = pd.to_numeric(base["stock_pct"], errors="coerce")
        fixed = pd.to_numeric(base["bond_pct"], errors="coerce") + pd.to_numeric(base["deposit_pct"], errors="coerce")
        add_factor((100 - ((stock-stock_target).abs() + (fixed-fixed_target).abs())/2).clip(0,100), 10)
        add_factor(pd.to_numeric(base["price_bubble_pct"], errors="coerce").abs(), 5, False)
        add_factor(base["top5_pct"], 5, False)
        base["امتیاز کل"] = total / weights.replace(0, float("nan"))
        base["پوشش داده ٪"] = weights
        base["نوسان تاریخی"] = pd.Series(all_vol)
        base["بیشترین افت تاریخی ٪"] = pd.Series(all_dd)

        # امتیاز هر صندوق زیر نام آن نمایش داده می‌شود.
        cols = st.columns(len(ids))
        for col, fund_id in zip(cols, ids):
            row = data[data["id"] == fund_id].iloc[0]
            score = base.loc[fund_id, "امتیاز کل"]
            coverage = base.loc[fund_id, "پوشش داده ٪"]
            with col:
                st.metric(f"{row['symbol']} | امتیاز", f"{score:.1f} از ۱۰۰" if pd.notna(score) else "داده کافی نیست")
                st.caption(f"پوشش معیارها: {coverage:.0f}٪")

        data["compare_name"] = data["symbol"].fillna(data["name"])
        data = data.set_index("compare_name")
        data["نوسان تاریخی"] = [base.loc[x, "نوسان تاریخی"] for x in data["id"]]
        data["بیشترین افت تاریخی ٪"] = [base.loc[x, "بیشترین افت تاریخی ٪"] for x in data["id"]]
        data["امتیاز کل"] = [base.loc[x, "امتیاز کل"] for x in data["id"]]
        data["پوشش داده ٪"] = [base.loc[x, "پوشش داده ٪"] for x in data["id"]]

        labels = {
            "name":"نام صندوق", "category_name":"دسته‌بندی", "manager":"مدیر",
            "initiation_date":"تاریخ آغاز فعالیت", "custodian":"متولی", "guarantor":"ضامن", "auditor":"حسابرس",
            "return_1d":"بازدهی ۱ روزه ٪", "return_week":"بازدهی ۱ هفته ٪",
            "return_month":"بازدهی ۱ ماهه ٪", "return_quarter":"بازدهی ۳ ماهه ٪",
            "return_six_month":"بازدهی ۶ ماهه ٪", "return_year":"بازدهی ۱ ساله ٪",
            "alpha_pct":"آلفا", "beta":"بتا", "sector_beta":"بتای صنعت",
            "نوسان تاریخی":"نوسان تاریخی", "بیشترین افت تاریخی ٪":"بیشترین افت تاریخی ٪",
            "reported_aum":"ارزش دارایی", "net_fund_flow":"جریان خالص پول",
            "stock_pct":"سهام ٪", "bond_pct":"اوراق ٪", "deposit_pct":"سپرده ٪",
            "cash_pct":"وجه نقد ٪", "other_pct":"سایر دارایی‌ها ٪", "top5_pct":"تمرکز پنج دارایی اول ٪",
            "price_bubble_pct":"حباب قیمتی ٪", "metal_total_bubble":"حباب کل فلزات",
            "turnover_pct":"گردش پرتفوی ٪", "gross_turnover_pct":"گردش ناخالص پرتفوی ٪",
            "purchases":"خرید پرتفوی", "sales":"فروش پرتفوی", "net_purchases":"خالص خرید پرتفوی",
            "holding_count":"تعداد دارایی‌های پرتفوی", "portfolio_weight":"مجموع وزن پرتفوی ٪",
            "individual_cash_flow":"جریان پول حقیقی", "individual_buy_value":"ارزش خرید حقیقی",
            "individual_sell_value":"ارزش فروش حقیقی", "latest_aum":"آخرین دارایی ثبت‌شده",
            "امتیاز کل":"امتیاز کل از ۱۰۰", "پوشش داده ٪":"پوشش معیارها ٪",
        }
        rows = []
        for key, label in labels.items():
            if key in data.columns:
                item = {"معیار": label}
                for name, row in data.iterrows():
                    item[name] = row[key] if pd.notna(row[key]) else "داده موجود نیست"
                rows.append(item)
        st.markdown("#### مقایسه تفکیکی اطلاعات")
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        st.caption("امتیازها رتبه نسبی در میان صندوق‌های موجود هستند. وزن‌ها مطابق مدل چندمعیاره پیشنهاد سبد است و امتیاز به سطح ریسک انتخاب‌شده وابسته است.")
with st.container():
    st.divider()
    st.subheader("جزئیات پرتفوی صندوق")
    fund_names = {
        f"{row['name']} ({row['symbol'] or 'بدون نماد'})": row["id"]
        for _, row in funds.iterrows()
    }
    chosen_fund = st.selectbox("انتخاب صندوق برای مشاهده پرتفوی", list(fund_names.keys()))
    fund_id = fund_names[chosen_fund]

    # اقلام آخرین پرتفوی را از پایگاه داده می‌خوانیم.
    with sqlite3.connect(f"file:{DB_PATH.resolve()}?mode=ro", uri=True) as db:
        portfolio = pd.read_sql_query(
            """
            SELECT holding, holding_symbol, holding_group,
                   quantity, market_value, weight
            FROM fund_portfolio
            WHERE fund_id = ?
              AND report_date = (
                  SELECT MAX(report_date)
                  FROM fund_portfolio
                  WHERE fund_id = ?
              )
            ORDER BY weight DESC
            """,
            db,
            params=(fund_id, fund_id),
        )

    if portfolio.empty:
        st.info("هنوز اطلاعات پرتفوی این صندوق در پایگاه داده موجود نیست.")
    else:
        st.caption(f"{len(portfolio):,} قلم دارایی در آخرین گزارش")
        st.dataframe(
            portfolio,
            use_container_width=True,
            hide_index=True,
            column_config={
                "holding": "دارایی",
                "holding_symbol": "نماد دارایی",
                "holding_group": "گروه",
                "quantity": st.column_config.NumberColumn("تعداد", format="%,.0f"),
                "market_value": st.column_config.NumberColumn("ارزش بازار", format="%,.0f"),
                "weight": st.column_config.NumberColumn("وزن ٪", format="%.2f%%"),
            },
        )


with st.container():
    st.divider()
    st.subheader("پیشنهاد سبد سرمایه‌گذاری")
    st.caption("امتیاز نهایی از بازدهی، نوسان، افت قیمت، آلفا و بتا، اندازه صندوق، ترکیب دارایی، حباب و تنوع پرتفوی ساخته می‌شود. معیارهای فاقد داده از محاسبه همان صندوق کنار گذاشته می‌شوند.")

    with st.form("recommendation_form"):
        risk_label = st.selectbox(
            "سطح ریسک‌پذیری",
            ["محافظه‌کار", "متوسط", "رشدگرا", "ریسک‌پذیر"],
        )
        amount = st.number_input(
            "مبلغ سرمایه‌گذاری (ریال)",
            min_value=0,
            value=0,
            step=10000000,
        )
        make_recommendation = st.form_submit_button("ساخت سبد پیشنهادی")

    if make_recommendation:
        # ریسک دسته‌بندی را به‌صورت ساده مشخص می‌کنیم.
        categories_text = funds["category_name"].fillna("")
        fund_risk = pd.Series(3, index=funds.index)
        fund_risk[categories_text.str.contains("درآمد ثابت", regex=False)] = 1
        fund_risk[categories_text.str.contains("مختلط", regex=False)] = 2
        fund_risk[categories_text.str.contains("طلا|نقره|سپرده کالایی", regex=True)] = 3
        fund_risk[categories_text.str.contains("سهام", regex=False)] = 4
        fund_risk[categories_text.str.contains("اهرم", regex=False)] = 5

        risk_limits = {
            "محافظه‌کار": 1,
            "متوسط": 3,
            "رشدگرا": 4,
            "ریسک‌پذیر": 5,
        }
        candidates = funds[fund_risk <= risk_limits[risk_label]].copy()

        # امتیازها را از چند معیار مستقل می‌سازیم.
        score_total = pd.Series(0.0, index=candidates.index)
        weight_total = pd.Series(0.0, index=candidates.index)
        component_scores = {}

        def add_score(name, values, weight, higher_is_better=True):
            values = pd.to_numeric(values, errors="coerce")
            if higher_is_better:
                scores = values.rank(pct=True) * 100
            else:
                scores = values.rank(ascending=False, pct=True) * 100
            component_scores[name] = scores
            score_total.loc[scores.notna()] += scores.dropna() * weight
            weight_total.loc[scores.notna()] += weight

        # بازدهی چنددوره‌ای
        return_score = pd.Series(0.0, index=candidates.index)
        return_weight = pd.Series(0.0, index=candidates.index)
        for column, weight in {
            "return_year": 0.35,
            "return_six_month": 0.30,
            "return_quarter": 0.20,
            "return_month": 0.15,
        }.items():
            values = pd.to_numeric(candidates[column], errors="coerce")
            ranked = values.rank(pct=True) * 100
            return_score.loc[ranked.notna()] += ranked.dropna() * weight
            return_weight.loc[ranked.notna()] += weight
        add_score("امتیاز بازدهی", return_score / return_weight.replace(0, float("nan")), 25)

        # نوسان و افت قیمت از تاریخچه روزانه موجود محاسبه می‌شوند.
        ids = candidates["investats_id"].dropna().unique().tolist()
        history = pd.DataFrame()
        if ids:
            marks = ",".join("?" for _ in ids)
            with sqlite3.connect(f"file:{DB_PATH.resolve()}?mode=ro", uri=True) as db:
                history = pd.read_sql_query(
                    f"""SELECT asset_id, return_date, close, return_1d
                        FROM asset_returns
                        WHERE asset_id IN ({marks})
                        ORDER BY asset_id, return_date""",
                    db,
                    params=ids,
                )

        volatility = pd.Series(index=candidates.index, dtype=float)
        drawdown = pd.Series(index=candidates.index, dtype=float)
        for index, row in candidates.iterrows():
            fund_history = history[history["asset_id"] == row["investats_id"]].copy()
            daily = pd.to_numeric(fund_history["return_1d"], errors="coerce").dropna()
            if len(daily) >= 5:
                volatility.loc[index] = daily.std()
            prices = pd.to_numeric(fund_history["close"], errors="coerce").dropna()
            if len(prices) >= 5:
                drawdown.loc[index] = ((prices / prices.cummax()) - 1).min() * 100

        add_score("امتیاز نوسان", volatility, 15, False)
        add_score("امتیاز افت قیمت", drawdown, 10)

        # آلفا و بتا، در صورت معتبر بودن داده
        add_score("امتیاز آلفا", candidates["alpha_pct"], 10)
        beta = pd.to_numeric(candidates["beta"], errors="coerce")
        beta = beta.where(beta.abs() <= 3)
        beta_targets = {
            "محافظه‌کار": 0.5,
            "متوسط": 0.8,
            "رشدگرا": 1.0,
            "ریسک‌پذیر": 1.2,
        }
        beta_fit = 100 - (beta - beta_targets[risk_label]).abs() * 50
        add_score("تناسب بتا", beta_fit.clip(0, 100), 10)

        # اندازه صندوق و ترکیب دارایی
        aum = pd.to_numeric(candidates["reported_aum"], errors="coerce")
        add_score("اندازه صندوق", aum.clip(lower=0).apply(lambda x: __import__("math").log1p(x)), 10)

        stock_target, fixed_target = {
            "محافظه‌کار": (10, 80),
            "متوسط": (35, 55),
            "رشدگرا": (65, 25),
            "ریسک‌پذیر": (80, 10),
        }[risk_label]
        stock = pd.to_numeric(candidates["stock_pct"], errors="coerce")
        fixed = (
            pd.to_numeric(candidates["bond_pct"], errors="coerce")
            + pd.to_numeric(candidates["deposit_pct"], errors="coerce")
        )
        allocation_fit = 100 - (
            (stock - stock_target).abs() + (fixed - fixed_target).abs()
        ) / 2
        add_score("تناسب ترکیب دارایی", allocation_fit.clip(0, 100), 10)

        # حباب زیاد و تمرکز بالای پرتفوی امتیاز را کاهش می‌دهند.
        bubble = pd.to_numeric(candidates["price_bubble_pct"], errors="coerce").abs()
        add_score("وضعیت حباب", bubble, 5, False)
        add_score("تنوع پرتفوی", candidates["top5_pct"], 5, False)

        candidates["score_coverage"] = weight_total
        candidates["score"] = score_total / weight_total.replace(0, float("nan"))
        for name, values in component_scores.items():
            candidates[name] = values
        candidates = candidates.dropna(subset=["score"])
        candidates = candidates[candidates["score_coverage"] >= 50]
        candidates = candidates.sort_values("score", ascending=False).head(5)

        if candidates.empty:
            st.warning("برای این سطح ریسک، اطلاعات کافی از چند معیار مختلف وجود ندارد. ابتدا داده‌های صندوق‌ها باید کامل‌تر شوند.")
        else:
            candidates["allocation_pct"] = 100 / len(candidates)
            candidates["reason"] = "امتیاز ترکیبی بازدهی، ریسک، آلفا و بتا، اندازه، ترکیب دارایی، حباب و تنوع پرتفوی"

            # مشخصات پیشنهاد و صندوق‌های آن را در جداول مرتبط ذخیره می‌کنیم.
            with sqlite3.connect(DB_PATH) as db:
                db.execute("PRAGMA foreign_keys = ON")
                profile_id = db.execute(
                    "INSERT INTO investor_profiles (risk_level, investment_amount) VALUES (?, ?)",
                    (
                        {
                            "محافظه‌کار": "conservative",
                            "متوسط": "moderate",
                            "رشدگرا": "growth",
                            "ریسک‌پذیر": "aggressive",
                        }[risk_label],
                        amount or None,
                    ),
                ).lastrowid
                recommendation_id = db.execute(
                    "INSERT INTO recommendations (profile_id) VALUES (?)",
                    (profile_id,),
                ).lastrowid

                for rank, (_, row) in enumerate(candidates.iterrows(), start=1):
                    db.execute(
                        """INSERT INTO recommendation_items
                           (recommendation_id, fund_id, rank, score, allocation_pct, reason)
                           VALUES (?, ?, ?, ?, ?, ?)""",
                        (
                            recommendation_id, int(row["id"]), rank,
                            float(row["score"]), float(row["allocation_pct"]),
                            row["reason"],
                        ),
                    )

            st.success(f"سبد پیشنهادی شماره {recommendation_id} ذخیره شد.")
            st.dataframe(
                candidates[
                    ["symbol", "name", "category_name", "score", "score_coverage", "امتیاز بازدهی", "امتیاز نوسان", "امتیاز افت قیمت", "امتیاز آلفا", "تناسب بتا", "اندازه صندوق", "تناسب ترکیب دارایی", "وضعیت حباب", "تنوع پرتفوی", "allocation_pct", "reason"]
                ],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "symbol": "نماد",
                    "name": "نام صندوق",
                    "category_name": "دسته‌بندی",
                    "score": st.column_config.NumberColumn("امتیاز کل", format="%.1f"),
                    "score_coverage": st.column_config.NumberColumn("پوشش داده ٪", format="%.0f%%"),
                    "امتیاز بازدهی": st.column_config.NumberColumn("بازدهی", format="%.1f"),
                    "امتیاز نوسان": st.column_config.NumberColumn("نوسان", format="%.1f"),
                    "امتیاز افت قیمت": st.column_config.NumberColumn("افت قیمت", format="%.1f"),
                    "امتیاز آلفا": st.column_config.NumberColumn("آلفا", format="%.1f"),
                    "تناسب بتا": st.column_config.NumberColumn("تناسب بتا", format="%.1f"),
                    "اندازه صندوق": st.column_config.NumberColumn("اندازه", format="%.1f"),
                    "تناسب ترکیب دارایی": st.column_config.NumberColumn("ترکیب دارایی", format="%.1f"),
                    "وضعیت حباب": st.column_config.NumberColumn("حباب", format="%.1f"),
                    "تنوع پرتفوی": st.column_config.NumberColumn("تنوع", format="%.1f"),
                    "allocation_pct": st.column_config.NumberColumn("سهم از سبد ٪", format="%.1f%%"),
                    "reason": "دلیل انتخاب",
                },
            )
            st.subheader("جزئیات امتیاز هر صندوق")

            # کاربر می‌تواند امتیاز هر صندوق را جداگانه بررسی کند.
            selected_index = st.selectbox(
                "صندوق مورد بررسی",
                candidates.index.tolist(),
                format_func=lambda i: f"{candidates.loc[i, 'symbol']} - {candidates.loc[i, 'name']}",
                key="score_detail_fund",
            )
            selected = candidates.loc[selected_index]

            factor_weights = {
                "امتیاز بازدهی": 25,
                "امتیاز نوسان": 15,
                "امتیاز افت قیمت": 10,
                "امتیاز آلفا": 10,
                "تناسب بتا": 10,
                "اندازه صندوق": 10,
                "تناسب ترکیب دارایی": 10,
                "وضعیت حباب": 5,
                "تنوع پرتفوی": 5,
            }

            detail_rows = []
            for factor, weight in factor_weights.items():
                score = selected[factor]
                if pd.notna(score):
                    effective_weight = weight / selected["score_coverage"] * 100
                    detail_rows.append({
                        "معیار": factor,
                        "وزن پایه ٪": weight,
                        "امتیاز معیار": score,
                        "وزن مؤثر ٪": effective_weight,
                        "اثر در امتیاز نهایی": score * effective_weight / 100,
                    })

            st.metric("امتیاز نهایی صندوق", f"{selected['score']:.1f} از ۱۰۰")
            st.metric("پوشش اطلاعات", f"{selected['score_coverage']:.0f} از ۱۰۰")
            st.dataframe(
                pd.DataFrame(detail_rows),
                use_container_width=True,
                hide_index=True,
                column_config={
                    "وزن پایه ٪": st.column_config.NumberColumn(format="%.0f%%"),
                    "امتیاز معیار": st.column_config.NumberColumn(format="%.1f"),
                    "وزن مؤثر ٪": st.column_config.NumberColumn(format="%.1f%%"),
                    "اثر در امتیاز نهایی": st.column_config.NumberColumn(format="%.2f"),
                },
            )

            with st.expander("روش محاسبه امتیازها"):
                st.write(
                    "امتیاز هر معیار از مقایسه صندوق با سایر گزینه‌های همین سطح ریسک به دست می‌آید. "
                    "در معیارهای بازدهی، آلفا، اندازه و تناسب، مقدار بیشتر امتیاز بهتری می‌گیرد. "
                    "در نوسان، حباب و تمرکز پرتفوی، مقدار کمتر بهتر است."
                )
                st.write(
                    "وزن پایه معیارها به‌ترتیب عبارت است از بازدهی ۲۵، نوسان ۱۵، افت قیمت ۱۰، "
                    "آلفا ۱۰، تناسب بتا ۱۰، اندازه صندوق ۱۰، ترکیب دارایی ۱۰، حباب ۵ و تنوع پرتفوی ۵ درصد."
                )
                st.write(
                    "اگر داده یک معیار موجود نباشد، آن معیار از امتیاز همان صندوق کنار گذاشته می‌شود "
                    "و وزن سایر معیارهای موجود متناسب با هم افزایش می‌یابد. حداقل پوشش لازم برای ورود به پیشنهاد ۵۰ درصد است."
                )

            st.caption("این امتیاز یک رتبه‌بندی مقایسه‌ای و آزمایشی است و تضمین‌کننده بازده آینده نیست.")

with st.container():
    st.divider()
    st.subheader("تاریخچه سبدهای پیشنهادی")
    st.caption("سبدهایی که قبلاً ساخته‌اید، در این بخش قابل مشاهده هستند.")

    # پیشنهادهای قبلی را بدون اتصال دوباره به API می‌خوانیم.
    with sqlite3.connect(f"file:{DB_PATH.resolve()}?mode=ro", uri=True) as db:
        saved = pd.read_sql_query(
            """
            SELECT r.id, r.created_at, r.method_version,
                   p.risk_level, p.investment_amount,
                   COUNT(i.fund_id) AS fund_count
            FROM recommendations r
            JOIN investor_profiles p ON p.id = r.profile_id
            LEFT JOIN recommendation_items i ON i.recommendation_id = r.id
            GROUP BY r.id
            ORDER BY r.id DESC
            """,
            db,
        )

    if saved.empty:
        st.info("هنوز سبد پیشنهادی ذخیره‌شده‌ای وجود ندارد.")
    else:
        risk_names = {
            "conservative": "محافظه‌کار",
            "moderate": "متوسط",
            "growth": "رشدگرا",
            "aggressive": "ریسک‌پذیر",
        }
        saved["سطح ریسک"] = saved["risk_level"].map(risk_names)
        saved["مبلغ سرمایه‌گذاری (ریال)"] = saved["investment_amount"]
        saved["تعداد صندوق"] = saved["fund_count"]
        saved["تاریخ ثبت"] = saved["created_at"]

        st.dataframe(
            saved[["id", "تاریخ ثبت", "سطح ریسک", "مبلغ سرمایه‌گذاری (ریال)", "تعداد صندوق"]],
            use_container_width=True,
            hide_index=True,
            column_config={
                "id": "شماره سبد",
                "مبلغ سرمایه‌گذاری (ریال)": st.column_config.NumberColumn(format="%,.0f"),
            },
        )

        # جزئیات سبد انتخاب‌شده را نمایش می‌دهیم.
        selected_recommendation = st.selectbox(
            "مشاهده جزئیات سبد",
            saved["id"].tolist(),
            format_func=lambda value: f"سبد شماره {value}",
            key="saved_recommendation",
        )
        with sqlite3.connect(f"file:{DB_PATH.resolve()}?mode=ro", uri=True) as db:
            items = pd.read_sql_query(
                """
                SELECT i.rank, f.symbol, f.name, f.category_name,
                       i.score, i.allocation_pct, i.reason
                FROM recommendation_items i
                JOIN funds f ON f.id = i.fund_id
                WHERE i.recommendation_id = ?
                ORDER BY i.rank
                """,
                db,
                params=(selected_recommendation,),
            )

        if items.empty:
            st.info("برای این سبد، صندوقی ثبت نشده است.")
        else:
            st.dataframe(
                items,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "rank": "رتبه",
                    "symbol": "نماد",
                    "name": "نام صندوق",
                    "category_name": "دسته‌بندی",
                    "score": st.column_config.NumberColumn("امتیاز", format="%.1f"),
                    "allocation_pct": st.column_config.NumberColumn("سهم از سبد ٪", format="%.1f%%"),
                    "reason": "دلیل انتخاب",
                },
            )

st.divider()
st.caption("منبع اطلاعات: داده‌های ذخیره‌شده از Investats API در پایگاه داده ایران‌فاندز")
