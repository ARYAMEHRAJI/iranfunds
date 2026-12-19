"""رابط ساده اولیه برای مشاهده و مقایسه صندوق‌های ایران."""

import sqlite3
from pathlib import Path

import pandas as pd
import streamlit as st


DB_PATH = Path("data/iranfunds.db")


# اطلاعات صندوق‌ها را فقط از دیتابیس محلی می‌خواند.
@st.cache_data
def load_funds():
    if not DB_PATH.exists():
        return pd.DataFrame()

    with sqlite3.connect(f"file:{DB_PATH.resolve()}?mode=ro", uri=True) as db:
        return pd.read_sql_query(
            """
            SELECT id, investats_id, symbol, name, category_name,
                   manager, latest_aum
            FROM funds
            WHERE active = 1
            ORDER BY name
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
    .block-container { max-width: 1250px; padding-top: 2rem; }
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
    st.info(
        "هنوز اطلاعات صندوقی در دیتابیس ثبت نشده است. "
        "پس از آماده‌شدن اتصال امن Investats و دریافت اطلاعات پایه، "
        "فهرست صندوق‌ها در این صفحه نمایش داده می‌شود."
    )
    st.caption("این صفحه به داده ساختگی یا اطلاعات خارج از Investats متکی نیست.")
    st.stop()

st.subheader("نمای کلی اطلاعات")
col1, col2, col3 = st.columns(3)
col1.metric("تعداد صندوق‌ها", f"{len(funds):,}")
col2.metric("تعداد دسته‌ها", f"{funds['category_name'].nunique():,}")
col3.metric("صندوق‌های دارای نماد", f"{funds['symbol'].notna().sum():,}")

tab_list, tab_compare = st.tabs(["فهرست صندوق‌ها", "مقایسه صندوق‌ها"])

with tab_list:
    st.subheader("جست‌وجو در صندوق‌ها")
    search = st.text_input("نام یا نماد صندوق را وارد کنید")
    categories = sorted(funds["category_name"].dropna().unique().tolist())
    selected_category = st.selectbox(
        "دسته‌بندی",
        ["همه دسته‌ها"] + categories,
    )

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
    st.dataframe(
        filtered[["symbol", "name", "category_name", "manager", "latest_aum"]],
        use_container_width=True,
        hide_index=True,
        column_config={
            "symbol": "نماد",
            "name": "نام صندوق",
            "category_name": "دسته‌بندی",
            "manager": "مدیر صندوق",
            "latest_aum": st.column_config.NumberColumn(
                "آخرین ارزش دارایی", format="%,.0f"
            ),
        },
    )

with tab_compare:
    st.subheader("مقایسه صندوق‌ها")
    options = {
        f"{row['name']} ({row['symbol'] or 'بدون نماد'})": row["id"]
        for _, row in funds.iterrows()
    }
    selected_names = st.multiselect(
        "حداکثر چهار صندوق را انتخاب کنید",
        list(options.keys()),
        max_selections=4,
    )

    if len(selected_names) < 2:
        st.info("برای شروع مقایسه، دست‌کم دو صندوق انتخاب کنید.")
    else:
        selected_ids = [options[name] for name in selected_names]
        comparison = funds[funds["id"].isin(selected_ids)].copy()
        st.dataframe(
            comparison[["symbol", "name", "category_name", "manager", "latest_aum"]],
            use_container_width=True,
            hide_index=True,
            column_config={
                "symbol": "نماد",
                "name": "نام صندوق",
                "category_name": "دسته‌بندی",
                "manager": "مدیر صندوق",
                "latest_aum": st.column_config.NumberColumn(
                    "آخرین ارزش دارایی", format="%,.0f"
                ),
            },
        )
        st.caption(
            "در گام بعد، شاخص‌های بازدهی و ریسک به این مقایسه اضافه می‌شوند."
        )

st.divider()
st.caption("منبع اطلاعات: داده‌های ذخیره‌شده از Investats API در دیتابیس محلی")
