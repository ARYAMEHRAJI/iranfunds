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
                aum.aum AS reported_aum,
                aum.net_fund_flow AS net_fund_flow,
                bubble.bubble_pct AS price_bubble_pct
            FROM funds f
            LEFT JOIN asset_returns_live l ON l.asset_id = f.investats_id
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
    st.subheader("مقایسه بازدهی صندوق‌ها")
    options = {
        f"{row['name']} ({row['symbol'] or 'بدون نماد'})": row["id"]
        for _, row in funds.iterrows()
    }
    selected_names = st.multiselect(
        "دو تا چهار صندوق را انتخاب کنید",
        list(options.keys()),
        max_selections=4,
    )

    if len(selected_names) < 2:
        st.info("برای مقایسه، دست‌کم دو صندوق انتخاب کنید.")
    else:
        selected_ids = [options[name] for name in selected_names]
        comparison = funds[funds["id"].isin(selected_ids)].copy()
        show_table(comparison)

    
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
    st.caption("امتیازها بر اساس رتبه نسبی بازدهی صندوق‌ها در دوره‌های موجود محاسبه می‌شوند.")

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

        # بازدهی‌ها را رتبه‌بندی می‌کنیم تا مقیاس دوره‌ها روی هم اثر نگذارد.
        horizons = {
            "return_year": 0.40,
            "return_six_month": 0.30,
            "return_quarter": 0.20,
            "return_month": 0.10,
        }
        score_total = pd.Series(0.0, index=candidates.index)
        weight_total = pd.Series(0.0, index=candidates.index)

        for column, weight in horizons.items():
            values = pd.to_numeric(candidates[column], errors="coerce")
            ranks = values.rank(pct=True) * 100
            score_total = score_total + ranks.fillna(0) * weight
            weight_total = weight_total + values.notna() * weight

        candidates["score"] = score_total / weight_total.replace(0, float("nan"))
        candidates = candidates.dropna(subset=["score"])
        candidates = candidates.sort_values("score", ascending=False).head(5)

        if candidates.empty:
            st.warning("برای این سطح ریسک، داده بازدهی کافی جهت پیشنهاد وجود ندارد.")
        else:
            candidates["allocation_pct"] = 100 / len(candidates)
            candidates["reason"] = "رتبه مناسب‌تر بازدهی در دوره‌های موجود و تناسب دسته‌بندی با سطح ریسک"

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
                    ["symbol", "name", "category_name", "score", "allocation_pct", "reason"]
                ],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "symbol": "نماد",
                    "name": "نام صندوق",
                    "category_name": "دسته‌بندی",
                    "score": st.column_config.NumberColumn("امتیاز", format="%.1f"),
                    "allocation_pct": st.column_config.NumberColumn("سهم از سبد ٪", format="%.1f%%"),
                    "reason": "دلیل انتخاب",
                },
            )
            st.caption("این پیشنهاد بر پایه رتبه بازدهی و دسته‌بندی است و تضمین‌کننده بازده آینده نیست.")

st.divider()
st.caption("منبع اطلاعات: داده‌های ذخیره‌شده از Investats API در پایگاه داده ایران‌فاندز")
