"""ایران‌فاندز: پیشنهاد سبد، مقایسه و بررسی تک‌صندوق."""

import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import altair as alt
import streamlit as st
import math

# معرفی مسیر پوشه src پیش از وارد کردن ماژول‌های پروژه
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from iranfunds.recommendation import classify_fund, fund_strategy, fund_peer_group, make_portfolio, score_breakdown, exclusion_report, portfolio_targets, peer_percentile, fund_alternatives, portfolio_overlap, final_fund_score
from iranfunds.database import initialize as initialize_database

# ساخت جدول‌ها و نماهای SQL در صورت نبودن آن‌ها، بدون حذف داده‌های قبلی
initialize_database()

DB_PATH = Path("data/iranfunds.db")
RISK_NAMES = ["محافظه‌کار", "متوسط", "رشدگرا", "ریسک‌پذیر"]
RISK_KEYS = {"محافظه‌کار": "conservative", "متوسط": "moderate",
             "رشدگرا": "growth", "ریسک‌پذیر": "aggressive"}


# خواندن اطلاعات صندوق‌ها از دیتابیس محلی، بدون درخواست جدید به API
@st.cache_data(ttl=60)
def load_funds():
    if not DB_PATH.exists():
        return pd.DataFrame()
    query = """
    SELECT f.id, f.investats_id, f.symbol, f.name,
           COALESCE(NULLIF(TRIM(f.category_name), ''), cat.name) AS category_name,
           f.manager, f.latest_aum,
           meta.initiation_date, meta.custodian, meta.guarantor, meta.auditor, meta.fund_type_id,
           live.updated_at AS live_updated_at,
           live.return_1d * 100 AS return_1d,
           live.return_week AS return_week,
           live.return_month AS return_month,
           live.return_quarter AS return_quarter,
           live.return_six_month AS return_six_month,
           live.return_year AS return_year,
           risk.alpha_pct, risk.beta, sector.beta AS sector_beta,
           alloc.report_date AS allocation_date,
           alloc.stock_pct, alloc.bond_pct, alloc.deposit_pct,
           alloc.cash_pct, alloc.other_pct, alloc.top5_pct,
           aum.aum AS reported_aum,
           bubble.bubble_pct AS price_bubble_pct,
           turnover.turnover_pct, turnover.gross_turnover_pct,
           portfolio.holding_count, portfolio.portfolio_weight,
           metal.total_bubble AS metal_total_bubble
    FROM funds f
    LEFT JOIN fund_categories cat ON cat.category_id = f.category_id
    LEFT JOIN fund_metadata meta ON meta.fund_id = f.id
    LEFT JOIN asset_returns_live live ON live.asset_id = f.investats_id
    LEFT JOIN fund_risk_metrics risk ON risk.fund_id = f.id
        AND risk.benchmark_type = 'market'
        AND risk.metric_date = (SELECT MAX(z.metric_date) FROM fund_risk_metrics z
                                WHERE z.fund_id=f.id AND z.benchmark_type='market')
    LEFT JOIN fund_risk_metrics sector ON sector.fund_id = f.id
        AND sector.benchmark_type = 'industry'
        AND sector.metric_date = (SELECT MAX(z.metric_date) FROM fund_risk_metrics z
                                  WHERE z.fund_id=f.id AND z.benchmark_type='industry')
    LEFT JOIN fund_asset_allocations alloc ON alloc.fund_id=f.id
        AND alloc.report_date=(SELECT MAX(z.report_date) FROM fund_asset_allocations z WHERE z.fund_id=f.id)
    LEFT JOIN fund_aum aum ON aum.fund_id=f.id
        AND aum.report_date=(SELECT MAX(z.report_date) FROM fund_aum z WHERE z.fund_id=f.id)
    LEFT JOIN fund_price_bubbles bubble ON bubble.fund_id=f.id
        AND bubble.bubble_date=(SELECT MAX(z.bubble_date) FROM fund_price_bubbles z WHERE z.fund_id=f.id)
    LEFT JOIN fund_portfolio_turnover turnover ON turnover.fund_id=f.id
        AND turnover.report_date=(SELECT MAX(z.report_date) FROM fund_portfolio_turnover z WHERE z.fund_id=f.id)
    LEFT JOIN (
        SELECT p.fund_id, COUNT(*) holding_count, SUM(p.weight) portfolio_weight
        FROM fund_portfolio p
        WHERE p.report_date=(SELECT MAX(z.report_date) FROM fund_portfolio z WHERE z.fund_id=p.fund_id)
        GROUP BY p.fund_id
    ) portfolio ON portfolio.fund_id=f.id
    LEFT JOIN fund_metal_bubbles metal ON metal.fund_id=f.id
        AND metal.bubble_date=(SELECT MAX(z.bubble_date) FROM fund_metal_bubbles z WHERE z.fund_id=f.id)
        AND metal.metal_type=(SELECT MAX(z.metal_type) FROM fund_metal_bubbles z
                              WHERE z.fund_id=f.id AND z.bubble_date=metal.bubble_date)
    WHERE f.active=1
    ORDER BY f.name
    """
    with sqlite3.connect(f"file:{DB_PATH.resolve()}?mode=ro", uri=True) as db:
        return pd.read_sql_query(query, db)


@st.cache_data(ttl=60)
def load_portfolio_holdings(fund_ids):
    """آخرین پرتفوی ذخیره‌شده هر صندوق منتخب را بدون درخواست API می‌خواند."""
    if not DB_PATH.exists() or not fund_ids:
        return pd.DataFrame()
    marks = ",".join("?" for _ in fund_ids)
    query = f"""
    SELECT p.fund_id, f.symbol AS fund_symbol, f.name AS fund_name,
           p.report_date, p.holding_key, p.holding, p.holding_symbol,
           p.holding_group, p.holding_investats_id, p.weight
    FROM fund_portfolio p
    JOIN funds f ON f.id = p.fund_id
    WHERE p.fund_id IN ({marks})
      AND p.report_date = (
          SELECT MAX(z.report_date) FROM fund_portfolio z
          WHERE z.fund_id = p.fund_id
      )
    """
    with sqlite3.connect(f"file:{DB_PATH.resolve()}?mode=ro", uri=True) as db:
        return pd.read_sql_query(query, db, params=list(fund_ids))


@st.cache_data(ttl=60)
def load_data_updated_at():
    """زمان آخرین همگام‌سازی ثبت‌شده با منبع داده را می‌خواند."""
    if not DB_PATH.exists():
        return None
    with sqlite3.connect(f"file:{DB_PATH.resolve()}?mode=ro", uri=True) as db:
        row = db.execute(
            """SELECT MAX(finished_at) FROM api_sync_log
               WHERE status IN ('success', 'partial') AND finished_at IS NOT NULL"""
        ).fetchone()
    return row[0] if row else None


def fund_class(row):
    return classify_fund(row)


@st.cache_data
def score_funds(funds, risk_level):
    data = funds.copy().set_index("id")
    # ترکیب دارایی قدیمی‌تر از ۹۰ روز برای امتیازدهی و تشخیص کلاس معتبر نیست.
    if "allocation_date" in data:
        allocation_date = pd.to_datetime(data["allocation_date"], errors="coerce")
        cutoff = pd.Timestamp.now(tz="UTC").tz_localize(None).normalize() - pd.Timedelta(days=90)
        stale = allocation_date.isna() | (allocation_date < cutoff)
        for column in ["stock_pct", "bond_pct", "deposit_pct", "top5_pct"]:
            if column in data:
                data.loc[stale, column] = np.nan
    data["سطح ریسک"] = risk_level
    data["نوع دارایی"] = [fund_class(row) for _, row in data.iterrows()]
    data["سبک صندوق"] = [fund_strategy(row) for _, row in data.iterrows()]
    data["گروه همتا"] = [fund_peer_group(row) for _, row in data.iterrows()]
    total = pd.Series(0.0, index=data.index)
    weight_sum = pd.Series(0.0, index=data.index)

    def add_score(values, weight, label, higher=True):
        values = pd.to_numeric(values, errors="coerce")
        ranked = peer_percentile(values, data["گروه همتا"], higher)
        data[label] = ranked
        score_weight = weight if isinstance(weight, pd.Series) else pd.Series(weight, index=data.index)
        data[label + " وزن مؤثر"] = score_weight
        total.loc[ranked.notna()] += ranked.dropna() * score_weight.loc[ranked.notna()]
        weight_sum.loc[ranked.notna()] += score_weight.loc[ranked.notna()]

    # بازدهی چنددوره‌ای با وزن بیشتر برای دوره‌های بلندتر
    returns = pd.Series(0.0, index=data.index)
    return_weights = pd.Series(0.0, index=data.index)
    for column, weight in {"return_year": .35, "return_six_month": .30,
                           "return_quarter": .20, "return_month": .15}.items():
        ranked = peer_percentile(data[column], data["گروه همتا"])
        returns.loc[ranked.notna()] += ranked.dropna() * weight
        return_weights.loc[ranked.notna()] += weight
    # وزن بازدهی متناسب با تعداد/پوشش دوره‌های موجود است؛ یک دوره تنها
    # نباید به‌تنهایی تمام وزن ۲۵ درصدی این معیار را دریافت کند.
    add_score(returns / return_weights.replace(0, np.nan),
              25 * return_weights, "امتیاز بازدهی")

    add_score(data["alpha_pct"], 10, "امتیاز آلفا")

    beta_targets = {"محافظه‌کار": .5, "متوسط": .8, "رشدگرا": 1.0, "ریسک‌پذیر": 1.2}
    beta = pd.to_numeric(data["beta"], errors="coerce")
    beta = beta.where(beta.abs() <= 3)
    beta_fit = (100 - (beta - beta_targets[risk_level]).abs() * 50).clip(0, 100)
    add_score(beta_fit, 10, "امتیاز بتا")

    aum = pd.to_numeric(data["reported_aum"], errors="coerce").fillna(data["latest_aum"])
    aum_score = aum.clip(lower=0).apply(lambda x: np.log1p(x) if pd.notna(x) else np.nan)
    add_score(aum_score, 10, "امتیاز اندازه دارایی")

    stock = pd.to_numeric(data["stock_pct"], errors="coerce")
    bond = pd.to_numeric(data["bond_pct"], errors="coerce")
    deposit = pd.to_numeric(data["deposit_pct"], errors="coerce")
    fixed = bond.fillna(0) + deposit.fillna(0)
    fixed = fixed.where(bond.notna() | deposit.notna())
    # ترکیب دارایی هر صندوق با ماهیت گروه خودش سنجیده می‌شود، نه با وزن کل سبد.
    fund_kind = data["نوع دارایی"]
    fit = pd.Series(np.nan, index=data.index, dtype=float)
    fixed_mask = fund_kind.eq("درآمد ثابت")
    equity_mask = fund_kind.isin(["سهامی", "سهامی اهرمی", "بخشی", "شاخصی"])
    fit.loc[fixed_mask] = 100 - (stock.loc[fixed_mask].abs() + (fixed.loc[fixed_mask] - 95).abs()) / 2
    fit.loc[equity_mask] = 100 - ((stock.loc[equity_mask] - 90).abs() + fixed.loc[equity_mask].abs()) / 2
    add_score(fit.clip(0, 100), 10, "امتیاز ترکیب دارایی")

    bubble = pd.to_numeric(data["price_bubble_pct"], errors="coerce")
    bubble = bubble.fillna(pd.to_numeric(data["metal_total_bubble"], errors="coerce"))
    add_score(bubble.abs(), 5, "امتیاز حباب", False)
    add_score(data["top5_pct"], 5, "امتیاز تنوع", False)

    data["امتیاز"] = total / weight_sum.replace(0, np.nan)
    data["مجموع وزن مؤثر"] = weight_sum
    data["پوشش داده ٪"] = weight_sum / 75 * 100
    return data.reset_index()


def sort_chart(data, category, value):
    """مرتب‌سازی دسته‌ها بر اساس بیشترین مقدار قدرمطلق."""
    if data.empty or category not in data.columns or value not in data.columns:
        return data
    order = (data.assign(_sort=pd.to_numeric(data[value], errors="coerce").abs())
             .groupby(category)["_sort"].max().sort_values(ascending=False).index.tolist())
    data = data.copy()
    data[category] = pd.Categorical(data[category], categories=order, ordered=True)
    return data.sort_values(category)


def show_copyable_table(data, **kwargs):
    """نمایش جدول فقط‌خواندنی با امکان انتخاب و کپی سلول‌ها."""
    st.data_editor(data, disabled=True, **kwargs)


def format_aum_billion(value):
    """ارزش دارایی به میلیارد تومان با یک رقم اعشار."""
    number = pd.to_numeric(value, errors="coerce")
    return f"{number / 10_000_000_000:,.1f}" if pd.notna(number) else "ناموجود"


def show_altair_bar(data, x, y, title, color=None, horizontal=False, sort_order="ascending"):
    """نمودار میله‌ای با فضای کافی برای برچسب‌ها و عنوان‌های فارسی."""
    if data.empty or x not in data.columns or y not in data.columns:
        st.info("برای این نمودار داده کافی وجود ندارد.")
        return

    # ترتیب دسته‌ها را بر اساس بیشترین مقدار عددی هر دسته تعیین می‌کنیم.
    # این روش برای نمودارهای چندرنگ هم درست عمل می‌کند.
    sort_values = data.assign(_chart_value=pd.to_numeric(data[y], errors="coerce"))
    category_order = (
        sort_values.groupby(x, observed=True)["_chart_value"]
        .max()
        .sort_values(ascending=(sort_order == "ascending"))
        .index.tolist()
    )

    axis_titles = {
        "return_year": "بازدهی یک‌ساله (٪)", "بازدهی": "بازدهی (٪)",
        "مقدار": "مقدار", "درصد": "درصد (٪)", "امتیاز": "امتیاز از ۱۰۰",
        "امتیاز معیار از ۱۰۰": "امتیاز از ۱۰۰",
        "ارزش دارایی (میلیارد تومان)": "ارزش دارایی (میلیارد تومان)",
        "وزن در پرتفوی (٪)": "وزن در پرتفوی (٪)",
    }
    value_title = axis_titles.get(y, y)
    numeric_values = pd.to_numeric(data[y], errors="coerce").dropna()
    min_value = float(numeric_values.min()) if not numeric_values.empty else 0.0
    max_value = float(numeric_values.max()) if not numeric_values.empty else 0.0
    # برای برچسب عددی در انتهای میله فضای خالی رزرو می‌کنیم تا داخل میله نیفتد.
    axis_min = min(0.0, min_value * 1.12)
    axis_max = max(0.0, max_value * 1.18)
    if axis_max == axis_min:
        axis_max = axis_min + 1.0

    tooltip = [
        alt.Tooltip(x, title=x),
        alt.Tooltip(y, title=value_title, format=",.2f"),
    ]
    base = alt.Chart(data).encode(tooltip=tooltip)
    color_encoding = alt.Color(color, title="گروه") if color else alt.value("#159b88")

    if horizontal:
        x_axis = alt.X(
            f"{y}:Q", title=value_title,
            scale=alt.Scale(domain=[axis_min, axis_max], nice=False),
            axis=alt.Axis(labelFontSize=11),
        )
        y_axis = alt.Y(
            f"{x}:N", title=None,
            sort=category_order,
            scale=alt.Scale(paddingInner=0.32, paddingOuter=0.18),
            axis=alt.Axis(labelLimit=220, labelPadding=12, labelFontSize=12,
                          labelAlign="right", labelOverlap=False),
        )
        bars = base.mark_bar(cornerRadiusEnd=7, size=18).encode(
            x=x_axis, y=y_axis,
            yOffset=alt.YOffset(color) if color else alt.Undefined,
            color=color_encoding,
        )
        labels = base.mark_text(align="left", baseline="middle", dx=9,
                                fontSize=11, fontWeight="bold",
                                color="#26364a", clip=False).encode(
            x=x_axis, y=y_axis,
            yOffset=alt.YOffset(color) if color else alt.Undefined,
            text=alt.Text(f"{y}:Q", format=",.1f"),
        )
        fig = alt.layer(bars, labels)
        chart_height = max(300, min(760, 44 * len(data)))
    else:
        x_axis = alt.X(
            f"{x}:N", title=None,
            sort=category_order,
            axis=alt.Axis(labelLimit=180, labelAngle=0),
        )
        y_axis = alt.Y(
            f"{y}:Q", title=value_title,
            scale=alt.Scale(domain=[axis_min, axis_max], nice=False),
        )
        bars = base.mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6).encode(
            x=x_axis, y=y_axis,
            xOffset=alt.XOffset(color) if color else alt.Undefined,
            color=color_encoding,
        )
        labels = base.mark_text(dy=-9, baseline="bottom", fontSize=10,
                                fontWeight="bold", color="#26364a", clip=False).encode(
            x=x_axis, y=y_axis,
            xOffset=alt.XOffset(color) if color else alt.Undefined,
            text=alt.Text(f"{y}:Q", format=",.1f"),
        )
        fig = alt.layer(bars, labels)
        chart_height = max(280, min(500, 42 * len(data)))

    st.altair_chart(
        fig.properties(height=chart_height, title=title, padding={"left": 18, "right": 18})
        .configure_view(strokeOpacity=0)
        .configure_axis(
            labelFont="Vazirmatn", titleFont="Vazirmatn",
            labelFontWeight="bold", titleFontWeight="bold",
            gridColor="#e9eef4", labelColor="#52647a",
            titleColor="#52647a", titleFontSize=12,
        )
        .configure_title(font="Vazirmatn", anchor="end", color="#17263a",
                         fontWeight="bold")
        .configure_legend(labelFont="Vazirmatn", titleFont="Vazirmatn",
                          labelFontWeight="bold", titleFontWeight="bold"),
        use_container_width=True,
    )


def show_altair_donut(data, category, value, title):
    """نمودار حلقوی با SVG؛ بدون وابستگی به کتابخانه نمودارسازی."""
    if data.empty:
        st.info("برای این نمودار داده کافی وجود ندارد.")
        return

    chart_data = data.copy()
    chart_data[value] = pd.to_numeric(chart_data[value], errors="coerce").fillna(0)
    chart_data[category] = chart_data[category].fillna("سایر").astype(str)
    chart_data = chart_data[chart_data[value] > 0]
    chart_data = chart_data.groupby(category, as_index=False)[value].sum()
    chart_data = chart_data.sort_values(value, ascending=False)

    total = chart_data[value].sum()
    if chart_data.empty or total <= 0:
        st.info("برای این نمودار داده کافی وجود ندارد.")
        return

    # هر گروه با یک قطعه مستقل از دایره و رنگ جداگانه نمایش داده می‌شود.
    palette = [
        "#2563EB", "#16A085", "#F59E0B", "#8B5CF6",
        "#0EA5E9", "#E11D48", "#65A30D", "#D97706",
        "#64748B", "#DB2777", "#0891B2", "#A16207",
    ]
    radius = 72
    circumference = 2 * math.pi * radius
    offset = 0.0
    segments = []
    legend = []

    for index, row in chart_data.reset_index(drop=True).iterrows():
        name = str(row[category])
        amount = float(row[value])
        share = amount / total
        length = circumference * share
        color = palette[index % len(palette)]
        segments.append(
            f'<circle cx="110" cy="110" r="{radius}" fill="none" '
            f'stroke="{color}" stroke-width="38" '
            f'stroke-dasharray="{length:.3f} {circumference:.3f}" '
            f'stroke-dashoffset="{-offset:.3f}" '
            f'transform="rotate(-90 110 110)" />'
        )
        offset += length
        legend.append(
            f'<div class="fund-donut-legend-row">'
            f'<span class="fund-donut-dot" style="background:{color}"></span>'
            f'<span class="fund-donut-name">{name}</span>'
            f'<b>{share:.1%}</b></div>'
        )

    svg = (
        '<svg viewBox="0 0 220 220" role="img" aria-label="نمودار حلقوی ترکیب دارایی">'
        '<circle cx="110" cy="110" r="72" fill="none" stroke="#e8edf3" stroke-width="38"/>'
        + "".join(segments) +
        '<circle cx="110" cy="110" r="48" fill="#ffffff"/>'
        '<text x="110" y="105" text-anchor="middle" font-size="13" '
        'font-family="Vazirmatn, sans-serif" fill="#52647a">ترکیب دارایی</text>'
        '<text x="110" y="127" text-anchor="middle" font-size="15" font-weight="700" '
        'font-family="Vazirmatn, sans-serif" fill="#17263a">۱۰۰٪</text></svg>'
    )
    html = (
        '<div class="fund-donut-wrap" dir="rtl">'
        f'<div class="fund-donut-title">{title}</div>'
        '<div class="fund-donut-content">'
        f'<div class="fund-donut-chart">{svg}</div>'
        f'<div class="fund-donut-legend">{"".join(legend)}</div>'
        '</div></div>'
    )
    st.markdown(html, unsafe_allow_html=True)


def show_bar(data, x, y, title, color=None, horizontal=False):
    show_altair_bar(data, x, y, title, color=color, horizontal=horizontal)


@st.fragment
def portfolio_score_panel(portfolio, scored):
    st.subheader("بررسی امتیاز معیارهای هر صندوق")
    with st.form("portfolio_score_form"):
        chosen = st.selectbox(
"صندوق مورد بررسی", portfolio["id"].tolist(),
            format_func=lambda fund_id: portfolio.loc[
                portfolio["id"] == fund_id, "name"
            ].iloc[0],
            key="portfolio_score_fund",
         filter_mode=None)
        st.form_submit_button("نمایش امتیاز معیارها", type="primary")
    details = score_breakdown(scored, int(chosen))
    if details.empty:
        st.warning("برای این صندوق داده کافی جهت نمایش جزئیات امتیاز وجود ندارد.")
        return
    show_altair_bar(details, "معیار", "امتیاز معیار از ۱۰۰",
                    "امتیاز معیارهای صندوق", horizontal=True)
    show_copyable_table(
        details[["معیار", "امتیاز معیار از ۱۰۰", "وزن پایه ٪", "وزن مؤثر خام ٪",
                  "وزن معیار ٪", "سهم در امتیاز نهایی"]]
        .rename(columns={
            "امتیاز معیار از ۱۰۰": "امتیاز از ۱۰۰",
            "وزن معیار ٪": "وزن نهایی پس از نرمال‌سازی ٪",
            "سهم در امتیاز نهایی": "امتیاز نهاییِ حاصل",
        }).round(2),
        hide_index=True, use_container_width=True,
    )
    final_score = final_fund_score(scored, int(chosen))
    st.caption(
        f"امتیاز نهایی این صندوق {final_score:.1f} از ۱۰۰ است. "
        "وزن معیارهای فاقد داده حذف و وزن معیارهای موجود متناسب‌سازی شده است."
    )


st.set_page_config(page_title="ایران‌فاندز", page_icon="📊", layout="wide")
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Vazirmatn:wght@400;500;600;700;800;900&display=swap');
:root{
 --navy:#101d32;--navy2:#172b46;--ink:#17263a;--muted:#718096;
 --paper:#f3f6fa;--surface:#fff;--line:#e4eaf1;--teal:#16a58b;
 --teal-soft:#e5f6f1;--gold:#e5b65b;--blue:#4779bd;--red:#c96b70;
 --shadow:0 12px 32px rgba(20,42,70,.055);
}
html,body,[data-testid="stAppViewContainer"],[data-testid="stMain"]{
 font-family:"Vazirmatn",sans-serif!important;background:var(--paper)!important;color:var(--ink)!important
}
[data-testid="stMainBlockContainer"]{max-width:100%!important;padding:18px clamp(16px,2.4vw,32px) 76px!important;direction:rtl!important}
[data-testid="stSidebar"]{display:none!important}
[data-testid="stAppViewContainer"]>section:not([data-testid="stSidebar"]){order:1!important}
[data-testid="stVegaLiteChart"]{direction:ltr!important;overflow:visible!important}
[data-testid="stVegaLiteChart"] svg{direction:ltr!important;overflow:visible!important}
[data-testid="stVegaLiteChart"] text{unicode-bidi:plaintext}
[data-testid="stHeader"]{background:transparent!important}
[data-testid="stToolbar"],#MainMenu,footer{visibility:hidden!important}
[data-testid="stMarkdownContainer"],[data-testid="stWidgetLabel"],[data-testid="stCaptionContainer"],label,p,h1,h2,h3{
 font-family:"Vazirmatn",sans-serif!important;direction:rtl!important;text-align:right!important
}
h1{font-size:clamp(27px,3vw,40px)!important;font-weight:900!important;color:var(--ink)!important;letter-spacing:-1px!important}
h2{font-size:24px!important;font-weight:900!important;color:var(--ink)!important;margin:28px 0 13px!important}
h3{font-size:17px!important;font-weight:850!important;color:var(--ink)!important}
p{line-height:2!important}
[data-testid="stCaptionContainer"] p{color:var(--muted)!important;font-size:12px!important}
.brandbar{
 display:flex;align-items:center;justify-content:space-between;gap:14px;
 padding:8px 2px 17px;border-bottom:1px solid #dfe6ee;margin-bottom:20px
}
.brandmark{display:flex;align-items:center;gap:12px;font-size:20px;font-weight:900;letter-spacing:-.6px;color:var(--navy)}
.brandicon{
 width:42px;height:42px;border-radius:14px;background:var(--navy);display:grid;place-items:center;
 color:#fff;font-size:22px;font-weight:900;box-shadow:0 6px 15px #101d3225
}
.brandmeta{font-size:10px;color:#7e8da0;font-weight:800;letter-spacing:1.4px}
.hero-new{
 position:relative;overflow:hidden;background:linear-gradient(112deg,#101d32 0%,#1a3552 68%,#1d5360 130%);
 color:#fff;border-radius:25px;padding:35px clamp(22px,4vw,48px) 34px;margin:0 0 17px;min-height:220px;
 box-shadow:0 18px 40px rgba(16,29,50,.14)
}
.hero-new:before{
 content:"";position:absolute;width:420px;height:420px;border:1px solid #ffffff19;border-radius:50%;
 left:-115px;top:-260px;box-shadow:0 0 0 38px #ffffff08,0 0 0 78px #ffffff06,0 0 0 118px #ffffff04
}
.hero-new:after{
 content:"";position:absolute;width:130px;height:130px;border-radius:50%;left:85px;bottom:-88px;
 background:linear-gradient(135deg,#16a58b55,#e5b65b33);filter:blur(2px)
}
.hero-kicker{display:inline-flex;align-items:center;gap:9px;color:#7de0c9;font-size:11px;font-weight:900}
.hero-kicker:before{content:"";width:7px;height:7px;background:#55d2b5;border-radius:50%;box-shadow:0 0 0 5px #55d2b51e}
.hero-new h1{
 color:#fff!important;font-size:clamp(32px,4.7vw,54px)!important;line-height:1.25!important;
 margin:14px 0 9px!important;font-weight:900!important;letter-spacing:-1.6px!important
}
.hero-new p{color:#d1dce8!important;font-size:13px!important;max-width:650px;margin:0!important}
.hero-side{position:absolute;left:clamp(22px,4vw,48px);bottom:31px;color:#91e4d1;font-size:10px;font-weight:900;letter-spacing:1.5px}
.st-key-main_menu{
 width:100%!important;box-sizing:border-box!important;
 background:#101d32!important;border:1px solid #263a52!important;border-radius:16px!important;
 padding:10px 14px!important;margin:0 0 17px!important;box-shadow:0 8px 22px #101d3224!important
}
.st-key-main_menu [role="radiogroup"]{
 display:flex!important;flex-direction:row!important;flex-wrap:nowrap!important;
 justify-content:center!important;align-items:center!important;gap:10px!important;
 direction:rtl!important;overflow-x:auto!important;width:100%!important
}
.st-key-main_menu [role="radio"]{
 flex:0 1 190px!important;min-width:0!important;justify-content:center!important;
 min-height:46px!important;border-radius:11px!important;
 background:#ffffff08!important;border:1px solid #ffffff12!important;
 color:#c5d2e0!important;font-weight:800!important;transition:.18s ease;white-space:nowrap!important
}
.st-key-main_menu [role="radio"][aria-checked="true"]{
 background:#1caa91!important;border-color:#1caa91!important;color:#fff!important;box-shadow:0 5px 13px #0003!important
}
.statstrip{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:13px 0 29px}
.statbox{
 position:relative;background:var(--surface);border:1px solid var(--line);border-radius:16px;
 padding:16px 19px;box-shadow:0 5px 18px #172b4608;overflow:hidden
}
.statbox:before{content:"";position:absolute;right:0;top:0;bottom:0;width:3px;background:var(--teal)}
.statbox span{display:block;color:#8090a3;font-size:10px;font-weight:800;margin-bottom:7px}
.statbox strong{display:block;font-size:21px;color:var(--navy);font-weight:900;letter-spacing:-.4px}
.statbox em{font-style:normal;color:#98a4b3;font-size:10px}
.page-intro{
 display:flex;align-items:center;justify-content:space-between;gap:18px;padding:20px 23px;margin:0 0 22px;
 background:linear-gradient(105deg,#fff,#f8fbfd);border:1px solid var(--line);border-radius:18px;
 box-shadow:0 7px 22px #172b4607
}
.page-intro .eyebrow{font-size:10px;color:var(--teal);font-weight:900;letter-spacing:1px}
.page-intro h2{font-size:25px!important;margin:5px 0 3px!important;letter-spacing:-.6px}
.page-intro p{margin:0;color:#7b899a;font-size:12px}
.page-index{background:var(--teal-soft);color:#087d69;border:1px solid #cceee4;border-radius:10px;padding:10px 14px;font-weight:900;font-size:11px;white-space:nowrap}
[data-testid="stVerticalBlockBorderWrapper"]{
 border:1px solid var(--line)!important;border-radius:18px!important;background:#fff!important;
 padding:19px 21px!important;box-shadow:var(--shadow)!important
}
[data-testid="stMetric"]{
 background:linear-gradient(145deg,#fff,#f8fbfd)!important;border:1px solid var(--line)!important;
 border-radius:15px!important;padding:14px 16px!important;min-height:92px
}
[data-testid="stMetricLabel"] p{font-size:10px!important;color:#7d8da0!important;font-weight:800!important}
[data-testid="stMetricValue"]{font-size:clamp(19px,2vw,27px)!important;color:var(--navy)!important;font-weight:900!important}
[data-testid="stTabs"]{margin:20px 0 24px!important}
[data-testid="stTabs"] [role="tablist"]{
 display:flex!important;gap:9px!important;padding:9px!important;
 background:linear-gradient(120deg,#ffffff,#f7fafc)!important;
 border:1px solid #e1e9f0!important;border-radius:17px!important;
 box-shadow:0 7px 22px #172b460c!important;flex-wrap:wrap!important;
}
[data-testid="stTabs"] button[role="tab"]{
 flex:1 1 auto!important;min-height:48px!important;
 border:1px solid transparent!important;border-radius:12px!important;
 background:#f3f6f9!important;color:#687b90!important;
 font-family:"Vazirmatn",sans-serif!important;font-size:13px!important;
 font-weight:850!important;padding:11px 17px!important;
 transition:all .18s ease!important;
}
[data-testid="stTabs"] button[role="tab"]:hover{
 background:#e9f5f2!important;color:#087d69!important;border-color:#ccebe2!important;
}
[data-testid="stTabs"] button[role="tab"][aria-selected="true"]{
 background:linear-gradient(120deg,#10243b,#176b68)!important;
 color:#fff!important;border-color:#176b68!important;
 box-shadow:0 6px 15px #12675b30!important;
}
[data-testid="stTabs"] button[role="tab"][aria-selected="true"] p{
 color:#fff!important;font-weight:900!important;
}
[data-testid="stTabs"] [data-baseweb="tab-highlight"]{display:none!important}
[data-testid="stTabs"] [data-baseweb="tab-border"]{display:none!important}
[data-testid="stSelectbox"] [data-baseweb="select"]>div,[data-testid="stTextInput"] input,
[data-testid="stNumberInput"] input,[data-testid="stTextArea"] textarea{
 min-height:46px!important;border:1px solid #dce5ed!important;border-radius:11px!important;background:#fff!important
}
[data-baseweb="popover"],[role="listbox"],[role="option"]{direction:rtl!important;text-align:right!important}
[data-testid="stRadio"] [role="radiogroup"]{direction:rtl!important;gap:8px!important}
[data-testid="stRadio"] [role="radiogroup"] label{
 border:1px solid #e1e8ef!important;border-radius:12px!important;padding:10px 13px!important;background:#fbfcfe!important
}
[data-testid="stRadio"] [role="radiogroup"] label:has(input:checked){
 border-color:#64bca9!important;background:#edf8f5!important;box-shadow:inset 0 0 0 1px #64bca9!important
}
.stButton>button,[data-testid="stFormSubmitButton"] button{
 min-height:46px!important;border-radius:11px!important;font-family:"Vazirmatn",sans-serif!important;font-weight:850!important;
 border:1px solid #dce5ed!important;transition:.18s ease!important
}
.stButton>button[kind="primary"],[data-testid="stFormSubmitButton"] button[kind="primary"]{
 background:var(--navy)!important;color:#fff!important;border:0!important;box-shadow:0 6px 15px #101d3222!important
}
.stButton>button[kind="primary"]:hover,[data-testid="stFormSubmitButton"] button[kind="primary"]:hover{
 background:#1b3b5d!important;color:#fff!important;transform:translateY(-1px)
}
[data-testid="stExpander"]{border:1px solid var(--line)!important;border-radius:13px!important;background:#fff!important;overflow:hidden!important;margin:9px 0!important}
[data-testid="stExpander"] summary{padding:13px 15px!important;background:#f8fafc!important;font-weight:800!important}
[data-testid="stDataFrame"],[data-testid="stTable"],[data-testid="stDataEditor"]{
 border:1px solid var(--line)!important;border-radius:13px!important;overflow:hidden!important;background:#fff!important
}
[data-testid="stPlotlyChart"]{
 border:1px solid var(--line)!important;border-radius:16px!important;background:#fff!important;
 padding:8px!important;margin:10px 0 17px!important;box-shadow:0 5px 18px #172b4608!important
}
[data-testid="stPlotlyChart"],.js-plotly-plot,.plot-container{direction:ltr!important}
[data-testid="stAlert"]{border-radius:13px!important;direction:rtl!important}
hr{border-color:#e3eaf1!important}
.wizard-top{
 background:linear-gradient(110deg,#101d32,#1c3c59);border-radius:18px;padding:19px 22px;margin:12px 0 15px;color:#fff;
 box-shadow:0 9px 22px #101d3218
}
.wizard-count{font-size:12px;font-weight:900;color:#83dfca;margin-bottom:12px}
.wizard-progress{height:7px;background:#ffffff25;border-radius:99px;overflow:hidden}
.wizard-progress span{display:block;height:100%;background:#48c5a6;border-radius:99px;transition:width .25s ease}
.wizard-hint{font-size:11px;color:#d0dce8;margin-top:11px}
.wizard-question{font-size:clamp(20px,2.7vw,29px);font-weight:900;line-height:1.8;color:var(--navy);margin:4px 0 5px}
.wizard-description{font-size:12px;color:#78889a;line-height:2;margin-bottom:19px}
[data-testid="stRadio"] [role="radiogroup"]{display:grid!important;grid-template-columns:1fr 1fr!important;gap:10px!important}
[data-testid="stRadio"] [role="radiogroup"] label{
 min-height:64px!important;display:flex!important;align-items:center!important;padding:13px 15px!important;
 background:#f9fbfd!important;border:1px solid #e3eaf1!important;border-radius:13px!important;transition:.15s ease!important
}
[data-testid="stRadio"] [role="radiogroup"] label:hover{border-color:#75c6b3!important;background:#f0faf7!important}
[data-testid="stRadio"] [role="radiogroup"] label:has(input:checked){
 background:#e9f7f2!important;border:1.5px solid #51b89e!important;box-shadow:inset 0 0 0 1px #51b89e!important
}
.picker-label{font-size:11px;font-weight:900;color:#718096;margin:4px 0 8px}
.single-fund-hero{
 position:relative;overflow:hidden;background:linear-gradient(112deg,#101d32,#1c5360);
 border-radius:20px;padding:25px 28px;color:#fff;margin:12px 0 16px;box-shadow:0 12px 27px #101d321f
}
.single-fund-hero:after{
 content:"";position:absolute;width:200px;height:200px;border:1px solid #ffffff25;border-radius:50%;
 left:26px;top:-115px;box-shadow:0 0 0 25px #ffffff08,0 0 0 50px #ffffff06
}
.single-fund-kicker{font-size:10px;letter-spacing:1px;color:#83dfca;font-weight:900}
.single-fund-symbol{font-size:33px;font-weight:900;margin:8px 0 2px}
.single-fund-name{font-size:13px;color:#d5e0eb}
.single-fund-tag{display:inline-block;margin-top:12px;padding:5px 10px;border-radius:8px;background:#ffffff18;color:#eaf4f5;font-size:10px}
.profile-result{
 display:flex;align-items:center;justify-content:space-between;gap:15px;flex-wrap:wrap;
 background:linear-gradient(112deg,#101d32,#1c5360);border-radius:19px;padding:22px 24px;color:white;
 margin:10px 0 17px;box-shadow:0 12px 27px #101d321b
}
.profile-eyebrow{font-size:10px;letter-spacing:1px;color:#83dfca;font-weight:900}
.profile-title{font-size:26px;font-weight:900;margin:5px 0}
.profile-subtitle{font-size:11px;color:#d0dce8}
.profile-pill{background:#ffffff14;border:1px solid #ffffff2a;border-radius:10px;padding:11px 14px;font-size:12px;font-weight:800;color:#fff}
@media(max-width:760px){
 [data-testid="stMainBlockContainer"]{padding:10px 4px 36px!important}
 .brandmeta{display:none}.brandbar{padding-bottom:12px;margin-bottom:13px}
 .hero-new{padding:25px 20px!important;min-height:190px;border-radius:19px}
 .hero-new h1{font-size:36px!important}.hero-side{display:none}
 .statstrip{grid-template-columns:1fr 1fr;gap:8px}.statbox:last-child{grid-column:span 2}
 .statbox{padding:13px}.statbox strong{font-size:18px}
 [data-testid="stMainBlockContainer"]{padding-left:12px!important;padding-right:12px!important}
 .st-key-main_menu{padding:8px!important}
 .st-key-main_menu [role="radiogroup"]{flex-direction:row!important;flex-wrap:nowrap!important;justify-content:center!important;overflow-x:auto!important;gap:5px!important}
 .st-key-main_menu [role="radio"]{width:auto!important;min-width:max-content!important;flex:0 0 auto!important;padding-left:9px!important;padding-right:9px!important}
 .page-intro{align-items:flex-start;padding:16px;gap:8px;flex-direction:column}
 .page-intro h2{font-size:22px!important}.page-index{align-self:flex-start}
 [data-testid="stHorizontalBlock"]{flex-wrap:wrap!important;gap:9px!important}
 [data-testid="stHorizontalBlock"]>div{min-width:100%!important;flex:1 1 100%!important}
 [data-testid="stTabs"] [role="tablist"]{flex-wrap:nowrap!important;overflow-x:auto!important}
 [data-testid="stTabs"] button[role="tab"]{white-space:nowrap!important}
 [data-testid="stRadio"] [role="radiogroup"]{grid-template-columns:1fr!important}
 .wizard-top{padding:16px}.wizard-question{font-size:21px}
 .profile-result{padding:18px}.profile-title{font-size:22px}
 [data-testid="stVerticalBlockBorderWrapper"]{padding:15px!important}
}

.app-topbar{display:flex;align-items:center;justify-content:space-between;padding:8px 0 20px;margin-bottom:22px;border-bottom:1px solid #e1e8ef}
.app-brand{display:flex;align-items:center;gap:10px;font-weight:950;color:#14243a;font-size:19px}
.app-brand-icon,.sidebar-brand-icon{width:39px;height:39px;border-radius:13px;background:linear-gradient(145deg,#19b89a,#087d70);display:grid;place-items:center;color:#fff;font-size:21px;font-weight:900;box-shadow:0 7px 17px #0a9c8030}
.app-brand-en{font-size:9px;letter-spacing:1.2px;color:#8a98a9;margin-right:8px}
.app-topnote{font-size:11px;color:#7a899a;font-weight:700}
.live-dot{display:inline-block;width:7px;height:7px;border-radius:50%;background:#20b998;margin-left:7px;box-shadow:0 0 0 4px #20b99820}
.sidebar-brand{display:flex;align-items:center;gap:11px;padding:8px 4px 23px;border-bottom:1px solid #ffffff1b;color:#fff}
.sidebar-brand strong{display:block;font-size:17px;font-weight:900}
.sidebar-brand small{display:block;color:#86a0b7;font-size:9px;letter-spacing:1.5px;margin-top:3px}
.sidebar-caption{color:#8da2b8;font-size:10px;font-weight:800;padding:20px 5px 9px}
.sidebar-foot{border-top:1px solid #ffffff1b;margin-top:28px;padding:16px 5px;color:#9eb0c2;font-size:10px;line-height:2}
.sidebar-foot span{font-size:8px;letter-spacing:1px;color:#637d96}
.home-hero{position:relative;overflow:hidden;padding:39px clamp(23px,4vw,48px);border-radius:26px;background:radial-gradient(circle at 12% 10%,#245a68 0,transparent 34%),linear-gradient(120deg,#101d32,#173752 70%,#126b65);color:#fff;margin:0 0 28px;box-shadow:0 20px 48px #10253c20}
.home-hero:after{content:"";position:absolute;left:-65px;bottom:-180px;width:370px;height:370px;border:1px solid #ffffff20;border-radius:50%;box-shadow:0 0 0 35px #ffffff08,0 0 0 75px #ffffff06}
.home-eyebrow,.launch-tag{font-size:9px;font-weight:900;letter-spacing:1.8px;color:#7ee1cb}
.home-hero h1{color:#fff!important;font-size:clamp(31px,4.2vw,48px)!important;line-height:1.45!important;margin:13px 0!important;font-weight:950!important}
.home-hero h1 span{color:#73ddc6}
.home-hero p{color:#c6d5e1!important;max-width:590px;font-size:13px!important;margin:0!important}
.section-kicker{font-size:9px;font-weight:900;letter-spacing:1.7px;color:#16a58b;margin:18px 0 8px}
.home-grid-title{display:flex;align-items:end;justify-content:space-between;margin:32px 0 12px}
.home-grid-title h2{margin:0!important}
.home-grid-title>span{font-size:10px;color:#8794a5}
.launch-card{position:relative;overflow:hidden;min-height:174px;padding:23px 24px;border:1px solid #e2e9f0;background:#fff;border-radius:19px;box-shadow:0 10px 30px #152b4308;margin-bottom:8px}
.launch-primary{background:linear-gradient(135deg,#fff,#eaf8f4);border-color:#cfeee5}
.launch-muted{background:#f7f9fc}
.launch-number{position:absolute;left:20px;top:17px;font-size:27px;font-weight:950;color:#e5edf2}
.launch-tag{color:#159b83}
.launch-card h3{margin:14px 0 7px!important;font-size:17px!important}
.launch-card p{color:#738196!important;font-size:11px!important;line-height:1.9!important;max-width:440px}
.launch-note{font-size:10px;color:#8998a9;margin-top:14px}
[data-testid="stMetric"]{background:#fff;border:1px solid #e5ebf1;border-radius:15px;padding:15px 17px;box-shadow:0 7px 22px #1c344b08}
[data-testid="stMetricLabel"] p{font-size:10px!important;color:#78879a!important;font-weight:700}
[data-testid="stMetricValue"]{font-size:22px!important;font-weight:900!important;color:#14243a!important}
@media(max-width:850px){[data-testid="stSidebar"]{min-width:0!important}.app-brand-en,.app-topnote{display:none}.home-grid-title{align-items:start;gap:8px;flex-direction:column}.home-hero{padding:27px 22px}.launch-card{min-height:160px}}

.workspace-heading{display:flex;justify-content:space-between;align-items:center;gap:25px;padding:31px 36px;margin:0 0 25px;border-radius:25px;background:linear-gradient(112deg,#101d32 0%,#183b50 62%,#087e73 130%);color:#fff;overflow:hidden;position:relative;min-height:210px}
.workspace-heading:after{content:"";position:absolute;width:310px;height:310px;border:1px solid #ffffff20;border-radius:50%;left:10%;top:-180px;box-shadow:0 0 0 35px #ffffff08,0 0 0 75px #ffffff06}
.workspace-heading h1{font-size:clamp(25px,3.3vw,39px)!important;line-height:1.55!important;color:#fff!important;font-weight:950!important;margin:9px 0!important}
.workspace-heading h1 span{color:#72ddc6}
.workspace-heading p{font-size:12px!important;color:#c5d5df!important;max-width:570px;line-height:2!important;margin:0!important}
.workspace-heading .section-kicker{color:#7ee1cb;margin:0}
.workspace-art{width:190px;height:155px;flex-shrink:0;position:relative;display:grid;place-items:center}
.art-ring{position:absolute;border:1px solid #8ce5d2aa;border-radius:50%}
.ring-one{width:135px;height:135px}.ring-two{width:94px;height:94px;border-style:dashed}
.art-core{width:65px;height:65px;border-radius:22px;background:#1cb498;color:#fff;display:grid;place-items:center;font-size:33px;font-weight:900;box-shadow:0 10px 35px #061d2b66}
.workspace-art small{position:absolute;bottom:-4px;left:2px;color:#a8d7ce;font-size:8px;letter-spacing:1.5px;line-height:1.4}
.compact-heading{min-height:190px}
.comparison-art,.fund-art{width:180px;height:130px;flex-shrink:0;display:grid;place-items:center;position:relative}
.compare-bars{height:94px;display:flex;align-items:end;gap:9px}
.compare-bars i{display:block;width:17px;border-radius:7px 7px 2px 2px;background:linear-gradient(#78e3cd,#149b85)}
.compare-bars i:nth-child(1){height:38%}.compare-bars i:nth-child(2){height:70%}.compare-bars i:nth-child(3){height:52%}.compare-bars i:nth-child(4){height:92%}.compare-bars i:nth-child(5){height:62%}
.comparison-art b{position:absolute;left:4px;top:7px;color:#fff;font-size:20px;font-weight:950}
.fund-art-circle{width:98px;height:98px;border-radius:30px;border:1px solid #83e3d1;background:linear-gradient(145deg,#ffffff16,#ffffff04);display:grid;place-items:center;color:#8ce4d1;font-size:55px;font-weight:950;transform:rotate(-8deg)}
.fund-art span{position:absolute;left:0;bottom:2px;color:#b1d6cf;font-size:8px;letter-spacing:2px;line-height:1.5}

.allocation-summary{padding:18px;border:1px solid #e2ecef;background:#fff;border-radius:15px;margin-bottom:10px}
.allocation-summary span,.allocation-summary small{display:block;font-size:10px;color:#8492a1}
.allocation-summary strong{display:block;font-size:30px;color:#14263c;font-weight:950;margin:5px 0}
.fund-card-kicker{font-size:8px;color:#14a087;font-weight:900;letter-spacing:1.1px}
.step-shell{padding:18px 22px;border:1px solid #e1eaf0;border-radius:17px;background:#fff;margin:12px 0 18px;box-shadow:0 8px 25px #102d4207}
.step-topline,.step-foot{display:flex;justify-content:space-between;align-items:center;font-size:11px;color:#75869a}
.step-topline b{color:#119b83;font-size:12px}
.step-track{height:6px;border-radius:9px;background:#edf2f5;overflow:hidden;margin:13px 0 9px}
.step-track span{height:100%;display:block;border-radius:9px;background:linear-gradient(90deg,#0d907e,#38c6a5)}
.step-foot{font-size:9px;color:#9aa7b5}
.question-overline{font-size:9px;color:#12a087;font-weight:900;letter-spacing:1px;margin-bottom:8px}
.wizard-question{font-size:21px!important;font-weight:900!important;line-height:1.8!important}
.wizard-description{font-size:11px!important;color:#8291a2!important;line-height:1.9!important}
.result-divider{display:flex;align-items:center;gap:14px;margin:35px 0 13px;color:#0f9b83;font-size:9px;font-weight:900;letter-spacing:2px}
.result-divider:after{content:"";height:1px;background:#dce7eb;flex:1}
.result-section-title{display:flex;justify-content:space-between;align-items:center;margin:15px 0 5px;font-weight:850;font-size:13px}
.result-section-title small{font-size:8px;color:#a1adba;letter-spacing:1.3px}
.compare-step-label{display:flex;align-items:center;gap:12px;margin:25px 0 13px}
.compare-step-label>span{width:34px;height:34px;display:grid;place-items:center;border-radius:11px;background:#e5f6f1;color:#0c9b82;font-size:12px;font-weight:950}
.compare-step-label b,.compare-step-label small{display:block}
.compare-step-label b{font-size:13px;color:#1c2b3d}
.compare-step-label small{font-size:9px;color:#8b99a8;margin-top:3px}
.single-profile-shell{padding:23px 27px;border-radius:21px;background:linear-gradient(110deg,#101e32,#183b50 75%,#087e73);color:#fff;margin:10px 0 18px}
.single-profile-top{display:flex;justify-content:space-between;align-items:center;color:#8bdcc9;font-size:9px;letter-spacing:1.2px;font-weight:850}
.profile-live{color:#b6dfd6;letter-spacing:0;font-size:9px}
.single-profile-main{display:flex;justify-content:space-between;align-items:center;margin-top:22px}
.single-profile-shell .single-fund-symbol{font-size:34px;font-weight:950;color:#fff}
.single-profile-shell .single-fund-name{font-size:15px;color:#d9e7ee;margin:4px 0 10px}
.single-profile-shell .single-fund-tag{display:inline-block;background:#ffffff16;border:1px solid #ffffff20;color:#a8dfd3;border-radius:20px;padding:5px 12px;font-size:9px}
.single-profile-monogram{width:80px;height:80px;border:1px solid #ffffff55;border-radius:24px;display:grid;place-items:center;font-size:48px;color:#84ddca;font-weight:950;transform:rotate(7deg)}
@media(max-width:750px){.workspace-heading{padding:25px 20px;min-height:0}.workspace-art,.comparison-art,.fund-art{display:none}.workspace-heading h1{font-size:27px!important}.single-profile-shell{padding:18px}.single-profile-monogram{width:58px;height:58px;font-size:34px}.single-profile-shell .single-fund-symbol{font-size:27px}}

/* اصلاح قطعی کنتراست منوی کناری */
[data-testid="stSidebar"],
[data-testid="stSidebar"] > div,
[data-testid="stSidebar"] section,
[data-testid="stSidebar"] [data-testid="stSidebarContent"],
[data-testid="stSidebar"] [data-testid="stVerticalBlock"],
[data-testid="stSidebar"] [data-testid="stElementContainer"]{
 background-color:#101d32!important;
 color:#f4f7fb!important;
}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"],
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] *,
[data-testid="stSidebar"] p,
[data-testid="stSidebar"] span,
[data-testid="stSidebar"] label{
 color:#f4f7fb!important;
}
[data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"]{
 background:transparent!important;
}
[data-testid="stSidebar"] [data-testid="stRadio"] [role="radio"],
[data-testid="stSidebar"] [data-testid="stRadio"] label,
[data-testid="stSidebar"] [role="radio"] label{
 background:#1a2c43!important;
 color:#e4edf6!important;
 border:1px solid #ffffff18!important;
 border-radius:12px!important;
}
[data-testid="stSidebar"] [data-testid="stRadio"] [role="radio"] *,
[data-testid="stSidebar"] [data-testid="stRadio"] label *{
 color:inherit!important;
}
[data-testid="stSidebar"] [data-testid="stRadio"] [role="radio"][aria-checked="true"],
[data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked){
 background:#159b83!important;
 border-color:#159b83!important;
 color:#ffffff!important;
}
[data-testid="stSidebar"] [data-testid="stRadio"] [role="radio"][aria-checked="true"] *,
[data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked) *{
 color:#ffffff!important;
}


/* جلوگیری از شکستن حروف و کلمات منوی کناری */
[data-testid="stSidebar"]{
 min-width:290px!important;
 width:290px!important;
}
[data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"]{
 width:100%!important;
}
[data-testid="stSidebar"] [data-testid="stRadio"] [role="radio"],
[data-testid="stSidebar"] [data-testid="stRadio"] label{
 box-sizing:border-box!important;
 width:100%!important;
 min-width:0!important;
 min-height:48px!important;
 height:auto!important;
 display:flex!important;
 align-items:center!important;
 justify-content:flex-start!important;
 padding:12px 14px!important;
 white-space:normal!important;
 word-break:keep-all!important;
 overflow-wrap:normal!important;
 line-height:1.9!important;
 text-align:right!important;
}
[data-testid="stSidebar"] [data-testid="stRadio"] [role="radio"] *,
[data-testid="stSidebar"] [data-testid="stRadio"] label *{
 white-space:normal!important;
 word-break:keep-all!important;
 overflow-wrap:normal!important;
 line-height:1.9!important;
}
@media(max-width:850px){
 [data-testid="stSidebar"]{min-width:290px!important;width:290px!important}
}


/* رنگ ثابت منوی بالای صفحه: دکمه‌های تیره و نوشته‌های روشن */
.st-key-main_menu [role="radiogroup"] [role="radio"],
.st-key-main_menu [role="radiogroup"] label{
  background:#172b46!important;
  color:#f3f7fb!important;
  border:1px solid #354b66!important;
}
.st-key-main_menu [role="radiogroup"] [role="radio"] *,
.st-key-main_menu [role="radiogroup"] label *{
  color:#f3f7fb!important;
}
.st-key-main_menu [role="radiogroup"] [role="radio"][aria-checked="true"],
.st-key-main_menu [role="radiogroup"] label:has(input:checked){
  background:#263e5b!important;
  border-color:#54718f!important;
  color:#ffffff!important;
}
.st-key-main_menu [role="radiogroup"] [role="radio"]:hover,
.st-key-main_menu [role="radiogroup"] label:hover{
  background:#203752!important;
  border-color:#54718f!important;
}

/* نمودار حلقوی SVG بدون وابستگی به کتابخانه خارجی */
.fund-donut-wrap{width:100%;padding:12px 4px 18px;}
.fund-donut-title{font-size:18px;font-weight:800;color:#17263a;text-align:right;margin:0 0 14px;}
.fund-donut-content{display:flex;align-items:center;justify-content:center;gap:26px;flex-wrap:wrap;}
.fund-donut-chart{width:min(100%,260px);flex:0 1 260px;}
.fund-donut-chart svg{display:block;width:100%;height:auto;}
.fund-donut-legend{flex:1 1 220px;min-width:190px;max-width:440px;}
.fund-donut-legend-row{display:flex;align-items:center;gap:9px;padding:7px 2px;border-bottom:1px solid #e8edf3;color:#26364a;font-size:13px;}
.fund-donut-dot{width:11px;height:11px;flex:0 0 11px;border-radius:50%;}
.fund-donut-name{flex:1;text-align:right;}
.fund-donut-legend-row b{font-variant-numeric:tabular-nums;}
@media(max-width:600px){.fund-donut-content{gap:12px}.fund-donut-chart{flex-basis:220px}.fund-donut-legend{flex-basis:100%;}}
</style>
<div class="app-topbar">
  <div class="app-brand"><span class="app-brand-icon">ف</span><span>ایران‌فاندز</span><span class="app-brand-en">INVESTMENT INTELLIGENCE</span></div>
  <div class="app-topnote"><span class="live-dot"></span> تحلیل بر پایه داده‌های ذخیره‌شده</div>
</div>
""", unsafe_allow_html=True)

funds = load_funds()
if funds.empty:
    st.error("دیتابیس صندوق‌ها پیدا نشد یا اطلاعاتی در آن وجود ندارد.")
    st.stop()

if st.session_state.get("home_route"):
    st.session_state["main_menu"] = st.session_state.pop("home_route")
menu = st.radio("", [
    "خانه", "معرفی سبد سرمایه‌گذاری", "مقایسه صندوق‌ها", "مشاهده تک‌صندوق"
], horizontal=True, label_visibility="collapsed", key="main_menu")
updated_at = load_data_updated_at()
if updated_at:
    updated_label = pd.to_datetime(updated_at, utc=True).tz_convert("Asia/Tehran").strftime("%Y/%m/%d - %H:%M")
else:
    updated_label = "ثبت نشده"
if menu == "خانه":
    st.markdown("""
    <section class="home-hero">
      <div class="home-eyebrow">YOUR INVESTMENT WORKSPACE</div>
      <h1>بازار را دقیق‌تر ببین.<br><span>هوشمندانه‌تر تصمیم بگیر.</span></h1>
      <p>یک فضای یکپارچه برای شناخت صندوق‌ها، سنجش عملکرد و ساخت سبد سرمایه‌گذاری بر پایه داده.</p>
    </section>
    """, unsafe_allow_html=True)
    st.markdown('<div class="section-kicker">نمای کلی پایگاه داده</div>', unsafe_allow_html=True)
    h1, h2, h3, h4 = st.columns(4)
    h1.metric("صندوق‌های فعال", f"{len(funds):,}", help="تعداد صندوق‌های فعال ثبت‌شده در پایگاه داده")
    h2.metric("دسته‌بندی‌ها", f"{funds['category_name'].nunique():,}")
    h3.metric("دارای داده بازدهی سالانه", f"{funds['return_year'].notna().sum():,}")
    h4.metric("آخرین به‌روزرسانی", updated_label.split(" - ")[0] if updated_label != "ثبت نشده" else "ثبت نشده")
    st.markdown('<div class="home-grid-title"><div><div class="section-kicker">DISCOVER</div><h2>از کجا شروع کنیم؟</h2></div><span>چهار مسیر برای تحلیل بهتر</span></div>', unsafe_allow_html=True)
    a, b = st.columns(2)
    with a:
        st.markdown('<div class="launch-card launch-primary"><div class="launch-number">01</div><div class="launch-tag">PORTFOLIO BUILDER</div><h3>سبد سرمایه‌گذاری خودت را بساز</h3><p>با پاسخ به چند پرسش، سطح ریسک را مشخص کن و ترکیب پیشنهادی صندوق‌ها را ببین.</p></div>', unsafe_allow_html=True)
        if st.button("شروع ساخت سبد ←", type="primary", use_container_width=True, key="home_portfolio"):
            st.session_state["home_route"] = "معرفی سبد سرمایه‌گذاری"
            st.rerun()
    with b:
        st.markdown('<div class="launch-card"><div class="launch-number">02</div><div class="launch-tag">FUND COMPARISON</div><h3>صندوق‌ها را مقایسه کن</h3><p>عملکرد، ریسک، اندازه و ترکیب دارایی چند صندوق را در کنار هم بررسی کن.</p></div>', unsafe_allow_html=True)
        if st.button("رفتن به مقایسه ←", use_container_width=True, key="home_compare"):
            st.session_state["home_route"] = "مقایسه صندوق‌ها"
            st.rerun()
    c1, c2 = st.columns(2)
    with c1:
        st.markdown('<div class="launch-card"><div class="launch-number">03</div><div class="launch-tag">FUND RESEARCH</div><h3>یک صندوق را عمیق بررسی کن</h3><p>پروفایل، بازدهی، ریسک، ترکیب دارایی و آخرین پرتفوی صندوق را ببین.</p></div>', unsafe_allow_html=True)
        if st.button("تحلیل یک صندوق ←", use_container_width=True, key="home_single"):
            st.session_state["home_route"] = "مشاهده تک‌صندوق"
            st.rerun()
    with c2:
        st.markdown('<div class="launch-card launch-muted"><div class="launch-number">04</div><div class="launch-tag">DATA TRANSPARENCY</div><h3>داده‌ها را با نگاه تحلیلی بخوان</h3><p>شاخص‌ها و امتیازها بر اساس داده‌های ذخیره‌شده محاسبه می‌شوند؛ نه پیش‌بینی قطعی آینده.</p><div class="launch-note">منبع داده: Investats API v2</div></div>', unsafe_allow_html=True)
    st.markdown('<div class="home-grid-title"><div><div class="section-kicker">MARKET SNAPSHOT</div><h2>نگاهی به عملکرد صندوق‌ها</h2></div><span>بر اساس آخرین داده موجود</span></div>', unsafe_allow_html=True)
    leaders = funds[["symbol", "name", "category_name", "return_year"]].copy()
    leaders["return_year"] = pd.to_numeric(leaders["return_year"], errors="coerce")
    leaders = leaders.dropna(subset=["return_year"]).sort_values("return_year", ascending=False).head(8)
    if not leaders.empty:
        leaders["نماد"] = leaders["symbol"].fillna("").astype(str).str.strip()
        leaders["نماد"] = leaders["نماد"].replace("", "بدون نماد")
        show_altair_bar(
            leaders, "نماد", "return_year",
            "بالاترین بازدهی یک‌ساله در داده‌های موجود",
            horizontal=True, sort_order="descending",
        )
    else:
        st.info("داده بازدهی یک‌ساله برای نمایش این بخش موجود نیست.")
    st.caption("رتبه‌بندی بازدهی صرفاً نمایش داده تاریخی موجود است و به‌تنهایی توصیه خرید یا تضمین بازده آینده نیست.")
elif menu == "معرفی سبد سرمایه‌گذاری":
    st.markdown("""
    <section class="workspace-heading">
      <div><div class="section-kicker">01 / PERSONAL PORTFOLIO</div><h1>سبد سرمایه‌گذاری،<br><span>متناسب با تصمیم‌های تو</span></h1>
      <p>چند پاسخ کوتاه بده تا سطح ریسک و ترکیب پیشنهادی صندوق‌ها بر اساس داده‌های موجود مشخص شود.</p></div>
      <div class="workspace-art"><div class="art-ring ring-one"></div><div class="art-ring ring-two"></div><div class="art-core">٪</div><small>SMART<br>ALLOCATION</small></div>
    </section>
    """, unsafe_allow_html=True)

    questions = [
        ("q1", "۱ از ۶", "برای چه مدتی قصد سرمایه‌گذاری داری؟", "مدت سرمایه‌گذاری روی میزان ریسکی که می‌توان پذیرفت اثر زیادی دارد.", ["کمتر از ۶ ماه", "۶ تا ۱۲ ماه", "۱ تا ۳ سال", "بیش از ۳ سال"]),
        ("q2", "۲ از ۶", "مهم‌ترین اولویت تو چیست؟", "اگر مجبور باشی یکی را انتخاب کنی، کدام برایت مهم‌تر است؟", ["اصل پولم کمتر در معرض نوسان باشد", "قدرت خریدم تا حد ممکن حفظ شود", "رشد مناسب با ریسک قابل‌کنترل می‌خواهم", "برای بیشترین رشد بلندمدت، نوسان را می‌پذیرم"]),
        ("q3", "۳ از ۶", "اگر سرمایه‌ات در چند هفته ۱۵ درصد افت کند، چه می‌کنی؟", "به واکنش واقعی خودت فکر کن، نه تصمیمی که در شرایط آرام می‌گیری.", ["احتمالاً می‌فروشم تا بیشتر ضرر نکنم", "بخشی را نقد می‌کنم تا خیالم راحت‌تر شود", "فعلاً نگه می‌دارم و علت افت را بررسی می‌کنم", "اگر دلیل بنیادی عوض نشده باشد، حتی ممکن است اضافه کنم"]),
        ("q7", "۴ از ۶", "حداکثر افت موقت سبدت را تا چه اندازه می‌توانی تحمل کنی؟", "این سؤال ظرفیت مالی تحمل زیان را می‌سنجد، نه واکنش احساسی تو هنگام افت بازار.", ["کمتر از ۵ درصد", "۵ تا ۱۰ درصد", "۱۰ تا ۲۰ درصد", "بیش از ۲۰ درصد"]),
        ("q5", "۵ از ۶", "در برابر افزایش سریع هزینه‌های زندگی چه رویکردی داری؟", "حفظ قدرت خرید مهم است، اما دارایی‌های ضدتورمی هم می‌توانند نوسان داشته باشند.", ["ثبات و نوسان کمتر برایم مهم‌تر است", "بخشی را کم‌ریسک نگه می‌دارم و بخشی را پوشش تورمی می‌دهم", "سهم قابل‌توجهی را به دارایی‌های ضدتورمی اختصاص می‌دهم", "برای حفظ قدرت خرید، نوسان زیاد طلا و سهام را هم می‌پذیرم"]),
        ("q6", "۶ از ۶", "تجربه‌ات از سرمایه‌گذاری چقدر است؟", "تجربه به‌تنهایی ریسک‌پذیری را تعیین نمی‌کند، اما در انتخاب ابزارهای پیچیده مهم است.", ["تجربه جدی ندارم و بیشتر پس‌انداز نقدی داشته‌ام", "بیشتر طلا، ارز یا سپرده بانکی داشته‌ام", "صندوق‌ها یا بورس را تجربه کرده‌ام", "چند دوره صعود و افت بازار را تجربه کرده‌ام و سبد متنوع داشته‌ام"]),
    ]
    step = st.session_state.setdefault("portfolio_step", 0)
    submitted = False
    amount_input = None

    if step < len(questions):
        key, count, question, hint, choices = questions[step]
        progress = int((step + 1) / len(questions) * 100)
        st.markdown(f"""
        <div class="step-shell">
          <div class="step-topline"><span>شناخت پروفایل سرمایه‌گذاری</span><b>{count}</b></div>
          <div class="step-track"><span style="width:{progress}%"></span></div>
          <div class="step-foot"><span>مرحله {step + 1} از ۶</span><span>{progress}٪ تکمیل‌شده</span></div>
        </div>
        """, unsafe_allow_html=True)
        with st.container(border=True):
            st.markdown(f'<div class="question-overline">پرسش کلیدی</div><div class="wizard-question">{question}</div><div class="wizard-description">{hint}</div>', unsafe_allow_html=True)
            st.radio("پاسخ خود را انتخاب کن", choices, key=key, label_visibility="collapsed")
        back_col, next_col = st.columns([1, 2])
        with back_col:
            if step > 0 and st.button("← سؤال قبلی", use_container_width=True, key="wizard_back"):
                st.session_state["portfolio_step"] = step - 1
                st.rerun()
        with next_col:
            next_label = "ادامه به سؤال بعدی ←" if step < len(questions) - 1 else "ادامه و ثبت مبلغ سرمایه‌گذاری ←"
            if st.button(next_label, type="primary", use_container_width=True, key="wizard_next"):
                st.session_state["portfolio_step"] = step + 1
                st.rerun()
    else:
        st.markdown("""
        <div class="wizard-top">
          <div class="wizard-count">مرحله پایانی</div>
          <div class="wizard-progress"><span style="width:100%"></span></div>
          <div class="wizard-hint">پرسش‌ها کامل شد. مبلغ سرمایه‌گذاری را وارد کن تا سبدت ساخته شود.</div>
        </div>
        """, unsafe_allow_html=True)
        with st.container(border=True):
            st.markdown('<div class="wizard-question">چه مبلغی را می‌خواهی سرمایه‌گذاری کنی؟</div><div class="wizard-description">مبلغ به تومان وارد می‌شود و سهم پیشنهادی هر صندوق محاسبه خواهد شد.</div>', unsafe_allow_html=True)
            amount_input = st.number_input(
                "مبلغ سرمایه‌گذاری به تومان", min_value=1, value=None, step=1000,
                format="%d", key="amount_input", placeholder="مثلاً ۱۰۰٬۰۰۰٬۰۰۰",
                help="این کادر فقط مقدار عددی می‌پذیرد."
            )
            if amount_input is not None and amount_input > 0:
                st.caption(f"مبلغ سرمایه‌گذاری: {amount_input:,.0f} تومان")
        back_col, finish_col = st.columns([1, 2])
        with back_col:
            if st.button("← بازگشت به سؤال آخر", use_container_width=True, key="wizard_back_amount"):
                st.session_state["portfolio_step"] = len(questions) - 1
                st.rerun()
        with finish_col:
            if st.button("تحلیل پاسخ‌ها و ساخت سبد", type="primary", use_container_width=True, key="wizard_finish"):
                if amount_input is not None and amount_input > 0:
                    submitted = True
                else:
                    st.error("برای دریافت پیشنهاد سبد، مبلغ سرمایه‌گذاری را وارد کن.")

    q1 = st.session_state.get("q1", "کمتر از ۶ ماه")
    q2 = st.session_state.get("q2", "اصل پولم کمتر در معرض نوسان باشد")
    q3 = st.session_state.get("q3", "احتمالاً می‌فروشم تا بیشتر ضرر نکنم")
    q7 = st.session_state.get("q7", "کمتر از ۵ درصد")
    q5 = st.session_state.get("q5", "ثبات و نوسان کمتر برایم مهم‌تر است")
    q6 = st.session_state.get("q6", "تجربه جدی ندارم و بیشتر پس‌انداز نقدی داشته‌ام")

    if submitted and (amount_input is None or amount_input <= 0):
        st.error("برای دریافت پیشنهاد سبد، ابتدا مبلغ سرمایه‌گذاری را وارد کن.")
    if submitted and amount_input is not None and amount_input > 0:
        amount = int(amount_input)

        points = (
            {"کمتر از ۶ ماه": 0, "۶ تا ۱۲ ماه": 1, "۱ تا ۳ سال": 2, "بیش از ۳ سال": 3}[q1]
            + {"اصل پولم کمتر در معرض نوسان باشد": 0, "قدرت خریدم تا حد ممکن حفظ شود": 1,
               "رشد مناسب با ریسک قابل‌کنترل می‌خواهم": 2,
               "برای بیشترین رشد بلندمدت، نوسان را می‌پذیرم": 3}[q2]
            + {"احتمالاً می‌فروشم تا بیشتر ضرر نکنم": 0, "بخشی را نقد می‌کنم تا خیالم راحت‌تر شود": 1,
               "فعلاً نگه می‌دارم و علت افت را بررسی می‌کنم": 2,
               "اگر دلیل بنیادی عوض نشده باشد، حتی ممکن است اضافه کنم": 3}[q3]
            + {"کمتر از ۵ درصد": 0, "۵ تا ۱۰ درصد": 1,
               "۱۰ تا ۲۰ درصد": 2, "بیش از ۲۰ درصد": 3}[q7]
        )
        risk_level = "محافظه‌کار" if points <= 3 else "متوسط" if points <= 6 else "رشدگرا" if points <= 9 else "ریسک‌پذیر"
        # افق بلند و رفتار فرصت‌طلبانه می‌تواند سطح ریسک را بالا ببرد.
        if q1 == "بیش از ۳ سال" and q3 == "اگر دلیل بنیادی عوض نشده باشد، حتی ممکن است اضافه کنم":
            risk_level = "ریسک‌پذیر"
        # محدودیت تحمل زیان همیشه اولویت دارد و نباید با پاسخ دیگری خنثی شود.
        if q1 == "کمتر از ۶ ماه" or q3 == "احتمالاً می‌فروشم تا بیشتر ضرر نکنم" or q7 == "کمتر از ۵ درصد":
            risk_level = "محافظه‌کار"
        elif q7 == "۵ تا ۱۰ درصد" and risk_level in ["رشدگرا", "ریسک‌پذیر"]:
            risk_level = "متوسط"

        inflation_hedge = (
            "کم" if q5 == "ثبات و نوسان کمتر برایم مهم‌تر است"
            else "زیاد" if q5 in [
                "سهم قابل‌توجهی را به دارایی‌های ضدتورمی اختصاص می‌دهم",
                "برای حفظ قدرت خرید، نوسان زیاد طلا و سهام را هم می‌پذیرم"
            ] else "متوسط"
        )
        experienced = q6 in [
            "صندوق‌ها یا بورس را تجربه کرده‌ام",
            "چند دوره صعود و افت بازار را تجربه کرده‌ام و سبد متنوع داشته‌ام",
        ]
        targets = portfolio_targets(
            risk_level, inflation_hedge, q1, experienced,
            priority=q2, behavior=q3, max_loss=q7, experience=q6
        )
        scored = score_funds(funds, risk_level)
        portfolio, missing = make_portfolio(
            scored, targets, exclude_sector=(risk_level == "محافظه‌کار"),
            conservative=(risk_level == "محافظه‌کار"), risk_level=risk_level,
            experienced=experienced, horizon=q1
        )
        if not portfolio.empty:
            portfolio["امتیاز"] = portfolio["id"].apply(
                lambda fund_id: final_fund_score(scored, int(fund_id))
            )

        # پاسخ‌های حساس فقط هشدار سازگاری ایجاد می‌کنند و نباید ساخت سبد را متوقف کنند.
        compatibility_message = None

        experience = {
            "تجربه جدی ندارم و بیشتر پس‌انداز نقدی داشته‌ام": "تازه‌کار",
            "بیشتر طلا، ارز یا سپرده بانکی داشته‌ام": "آشنا با دارایی‌های رایج",
            "صندوق‌ها یا بورس را تجربه کرده‌ام": "آشنا با صندوق و بورس",
            "چند دوره صعود و افت بازار را تجربه کرده‌ام و سبد متنوع داشته‌ام": "باتجربه",
        }[q6]

        save_message = "سبد پیشنهادی ذخیره نشد."
        if not portfolio.empty:
            if amount > 0:
                portfolio["مبلغ پیشنهادی (تومان)"] = portfolio["سهم پیشنهادی ٪"] * amount / 100
            try:
                with sqlite3.connect(DB_PATH) as db:
                    db.execute("PRAGMA foreign_keys=ON")
                    profile_id = db.execute(
                        "INSERT INTO investor_profiles (risk_level, investment_amount) VALUES (?, ?)",
                        (RISK_KEYS[risk_level], amount or None)).lastrowid
                    rec_id = db.execute(
                        "INSERT INTO recommendations (profile_id) VALUES (?)",
                        (profile_id,)).lastrowid
                    for rank, (_, item) in enumerate(portfolio.iterrows(), 1):
                        db.execute("""INSERT INTO recommendation_items
                            (recommendation_id, fund_id, rank, score, allocation_pct, reason)
                            VALUES (?, ?, ?, ?, ?, ?)""",
                            (rec_id, int(item["id"]), rank, final_fund_score(scored, int(item["id"])),
                             float(item["سهم پیشنهادی ٪"]), "رتبه‌بندی چندمعیاره با کنترل پوشش داده"))
                save_message = "پیشنهاد این مرحله در تاریخچه ذخیره شد."
            except Exception as error:
                save_message = f"ذخیره تاریخچه انجام نشد: {error}"

        personality = {
            "محافظه‌کار": "حفظ‌کننده سرمایه",
            "متوسط": "متعادل و سنجیده",
            "رشدگرا": "سرمایه‌گذار رشدگرا",
            "ریسک‌پذیر": "جست‌وجوگر رشد",
        }[risk_level]
        reasons = [
            f"افق زمانی: {q1}. این پاسخ در تعیین میزان نوسانی که می‌توان پذیرفت اثر دارد.",
            f"اولویت اصلی: {q2}. این پاسخ جهت‌گیری میان ثبات، حفظ قدرت خرید و رشد را مشخص می‌کند.",
            f"رفتار در افت بازار: {q3}. این پاسخ برای سنجش تحمل زیان و واکنش رفتاری استفاده شده است.",
            f"ظرفیت تحمل زیان: {q7}. این پاسخ حداکثر افت مالی قابل‌تحمل را در تعیین سطح ریسک وارد می‌کند.",
            f"نگاه به تورم: {q5}. این پاسخ برای توضیح ترجیح سرمایه‌گذار ثبت می‌شود، اما درصدهای ثابت گروه‌های دارایی را تغییر نمی‌دهد.",
            f"تجربه سرمایه‌گذاری: {q6}. این پاسخ در تعیین مجاز بودن صندوق‌های پیچیده و اهرمی اثر دارد.",
        ]

        st.session_state["portfolio_result"] = {
            "risk_level": risk_level, "personality": personality, "reasons": reasons,
            "targets": targets, "scored": scored, "portfolio": portfolio,
            "missing": missing, "amount": amount, "experience": experience,
            "compatibility_message": compatibility_message,
            "save_message": save_message,
        }
        st.session_state.pop("portfolio_score_fund", None)

    # نتیجه پس از تغییر هر کنترل هم باقی می‌ماند و دوباره در دیتابیس ذخیره نمی‌شود.
    if "portfolio_result" in st.session_state:
        result = st.session_state["portfolio_result"]
        risk_level = result["risk_level"]
        targets = result["targets"]
        scored = result["scored"]
        portfolio = result["portfolio"]
        missing = result["missing"]
        st.markdown('<div class="result-divider"><span>YOUR INVESTOR PROFILE</span></div>', unsafe_allow_html=True)
        st.header("پروفایل سرمایه‌گذاری تو")
        st.markdown(f"""
        <div class="profile-result">
          <div><div class="profile-eyebrow">YOUR INVESTOR PROFILE</div><div class="profile-title">{result.get("personality", "متعادل و سنجیده")}</div><div class="profile-subtitle">پروفایل سرمایه‌گذاری تو بر اساس پاسخ‌ها آماده شد.</div></div>
          <div class="profile-pill">سطح ریسک: {risk_level}</div>
          <div class="profile-pill">تجربه: {result["experience"]}</div>
        </div>
        """, unsafe_allow_html=True)
        st.markdown('<div class="result-section-title"><span>منطق پیشنهاد</span><small>WHY THIS PROFILE</small></div>', unsafe_allow_html=True)
        with st.expander("مشاهده پاسخ‌ها و دلایل تعیین سطح ریسک", expanded=False):
            for reason in result.get("reasons", []):
                st.write("• " + reason)
        st.markdown(
            "**راهبرد پیشنهادی:** درصد پایه هر گروه دارایی فقط بر اساس سطح ریسک انتخاب‌شده و از جدول ثابت همان سطح تعیین می‌شود. پاسخ‌های دیگر پرسشنامه برای تشخیص سطح ریسک و محدودیت انتخاب صندوق‌ها به کار می‌روند و درصدهای پایه را مستقیماً تغییر نمی‌دهند. "
            "درآمد ثابت برای کاهش نوسان است و لزوماً هم‌پای تورم رشد نمی‌کند. افزایش سهم طلا و سهام می‌تواند پوشش تورمی را بیشتر کند، "
            "اما نوسان و احتمال زیان کوتاه‌مدت را نیز بالا می‌برد."
        )
        leverage_weight = 10 if risk_level == "ریسک‌پذیر" and experienced and q1 in ["۱ تا ۳ سال", "بیش از ۳ سال"] else 0
        if leverage_weight > 0:
            st.caption(f"سقف هدف صندوق‌های سهامی اهرمی در این پیشنهاد: {leverage_weight:.1f}٪. این گروه فقط برای سرمایه‌گذار باتجربه و افق زمانی بلندتر فعال می‌شود.")
        else:
            st.caption("در این پیشنهاد سهمی برای صندوق‌های اهرمی در نظر گرفته نشده است؛ افق زمانی، سطح ریسک یا تجربه سرمایه‌گذاری برای پذیرش ریسک اهرم کافی نیست.")

        st.markdown('<div class="result-divider"><span>YOUR PORTFOLIO</span></div>', unsafe_allow_html=True)
        st.header("ترکیب پیشنهادی سرمایه")
        st.caption("وزن هر صندوق از الگوی تخصیص سطح ریسک و امتیاز چندمعیاره آن به دست آمده است.")
        if portfolio.empty:
            if result.get("compatibility_message"):
                st.warning(result["compatibility_message"])
            else:
                st.warning("با داده‌های فعلی، صندوق واجد شرایط کافی برای ساخت سبد پیدا نشد.")
        else:
            actual_groups = portfolio.groupby("نوع دارایی")["سهم پیشنهادی ٪"].sum()
            allocation_rows = []
            for kind, target_weight in targets.items():
                actual_weight = float(actual_groups.get(kind, 0))
                if float(target_weight) > 0 or actual_weight > 0:
                    allocation_rows.append({"گروه دارایی": kind, "وزن ثابت هدف ٪": float(target_weight), "وزن نهایی ٪": actual_weight})
            alloc_col, summary_col = st.columns([1.55, 1])
            with alloc_col:
                st.markdown("**ترکیب گروه‌های دارایی**")
                portfolio_mix = pd.DataFrame(allocation_rows)
                portfolio_mix = portfolio_mix[portfolio_mix["وزن نهایی ٪"] > 0]
                show_altair_donut(portfolio_mix, "گروه دارایی", "وزن نهایی ٪",
                                  "سهم هر گروه از کل سبد")
            with summary_col:
                st.markdown('<div class="allocation-summary"><span>تعداد صندوق‌های منتخب</span><strong>' + str(len(portfolio)) + '</strong><small>صندوق در سبد پیشنهادی</small></div>', unsafe_allow_html=True)
                st.markdown('<div class="allocation-summary"><span>مجموع سرمایه تخصیص‌یافته</span><strong>۱۰۰٪</strong><small>تمام سرمایه بین گزینه‌های واجد شرایط توزیع شده</small></div>', unsafe_allow_html=True)
                if result["amount"]:
                    st.markdown('<div class="allocation-summary"><span>سرمایه اولیه</span><strong style="font-size:21px">' + f'{result["amount"]:,.0f}' + '</strong><small>تومان</small></div>', unsafe_allow_html=True)
            with st.expander("جزئیات وزن هدف و وزن نهایی هر گروه"):
                show_copyable_table(pd.DataFrame(allocation_rows).round(2), hide_index=True, use_container_width=True)
            if "ذخیره شد" in result["save_message"]:
                st.success(result["save_message"])
            else:
                st.warning(result["save_message"])

            for _, item in portfolio.iterrows():
                display_score = final_fund_score(scored, int(item["id"]))
                with st.container(border=True):
                    cols = st.columns([3, 1, 1])
                    symbol = str(item.get("symbol") or "").strip()
                    cols[0].markdown('<div class="fund-card-kicker">SELECTED FUND · ' + str(item["نوع دارایی"]) + '</div>', unsafe_allow_html=True)
                    cols[0].markdown("### " + (symbol if symbol else "نماد ثبت نشده"))
                    cols[0].caption(str(item["name"]))
                    cols[1].metric("امتیاز نسبی", f'{display_score:.1f}')
                    cols[2].metric("وزن سبد", f'{item["سهم پیشنهادی ٪"]:.1f}٪')
                    st.caption(f'دسته‌بندی ثبت‌شده در Investats: {item["category_name"] or "نامشخص"}')
                    st.caption(f'گروه دارایی: {item["نوع دارایی"]} | سبک صندوق: {item.get("سبک صندوق", "نامشخص")} | پوشش داده: {item["پوشش داده ٪"]:.0f}٪')
                    if item.get("سبک صندوق") == "اهرمـی":
                        st.warning("این صندوق اهرمی است و می‌تواند در افت بازار زیان شدیدتری ایجاد کند. وزن آن در سبد محدود شده است.")
                    details = score_breakdown(scored, int(item["id"]))
                    if not details.empty:
                        strongest = details.sort_values("امتیاز معیار از ۱۰۰", ascending=False).head(3)
                        st.markdown("**سه معیار با امتیاز بالاتر:**")
                        st.write("، ".join(f'{r["معیار"]} ({r["امتیاز معیار از ۱۰۰"]:.0f})' for _, r in strongest.iterrows()))
                    if result["amount"]:
                        st.caption(f'مبلغ پیشنهادی تقریبی: {item["سهم پیشنهادی ٪"] * result["amount"] / 100:,.0f} تومان')

            st.subheader("صندوق‌های جایگزین هر گروه")
            alternatives = fund_alternatives(
                scored, portfolio, targets, risk_level=risk_level,
                experienced=experienced, horizon=q1, top_n=3
            )
            if alternatives.empty:
                st.info("صندوق جایگزین واجد شرایطی با حداقل پوشش و امتیاز فعلی پیدا نشد.")
            else:
                st.caption(
                    "سه گزینه بعدی هر گروه بر اساس امتیاز و پوشش داده نمایش داده می‌شوند. "
                    "اختلاف امتیاز با ضعیف‌ترین صندوق منتخب همان گروه سنجیده شده است؛ "
                    "این گزینه‌ها به‌صورت خودکار وارد سبد نمی‌شوند."
                )
                for kind, choices in alternatives.groupby("نوع دارایی", sort=False):
                    with st.expander(f"گزینه‌های جایگزین گروه {kind}", expanded=True):
                        shown = choices[[
                            "رتبه جایگزین", "symbol", "name", "سبک صندوق", "امتیاز",
                            "پوشش داده ٪", "امتیاز منتخب مبنا", "اختلاف با منتخب"
                        ]].rename(columns={
                            "رتبه جایگزین": "رتبه", "symbol": "نماد",
                            "name": "نام صندوق", "سبک صندوق": "سبک",
                            "امتیاز": "امتیاز نسبی", "پوشش داده ٪": "پوشش داده ٪",
                            "امتیاز منتخب مبنا": "امتیاز ضعیف‌ترین منتخب",
                            "اختلاف با منتخب": "اختلاف امتیاز",
                        })
                        show_copyable_table(shown.round(2), hide_index=True, use_container_width=True)

            st.subheader("تحلیل هم‌پوشانی پرتفوی صندوق‌ها")
            holding_data = load_portfolio_holdings(
                tuple(portfolio["id"].astype(int).tolist())
            )
            overlap_pairs, shared_exposures, holding_coverage = portfolio_overlap(
                holding_data, portfolio
            )
            st.caption(
                "این تحلیل از آخرین پرتفوی ذخیره‌شده هر صندوق استفاده می‌کند. "
                "تاریخ گزارش صندوق‌ها ممکن است متفاوت باشد و نتایج، برآوردی از هم‌پوشانی دارایی‌های قابل‌شناسایی است."
            )
            has_holdings = (
                not holding_coverage.empty
                and pd.to_numeric(holding_coverage["تعداد دارایی"], errors="coerce").fillna(0).sum() > 0
            )
            if has_holdings:
                st.markdown("**تازگی و پوشش گزارش پرتفوی**")
                show_copyable_table(
                    holding_coverage[[
                        "نماد صندوق", "تاریخ گزارش", "تعداد دارایی",
                        "مجموع وزن گزارش‌شده ٪", "وزن در سبد ٪"
                    ]].round(2),
                    hide_index=True, use_container_width=True
                )
            else:
                st.warning(
                    "برای صندوق‌های این سبد، داده پرتفوی قابل‌شناسایی در پایگاه داده محلی موجود نیست. "
                    "این بخش بدون دریافت اطلاعات جدید از Investats قابل محاسبه نیست."
                )
            report_dates = pd.to_datetime(holding_coverage["تاریخ گزارش"], errors="coerce")
            if report_dates.notna().any():
                oldest_report = report_dates.min()
                report_age = (pd.Timestamp.now().normalize() - oldest_report.normalize()).days
                if report_age > 90:
                    st.warning(
                        f"قدیمی‌ترین گزارش پرتفوی منتخب {report_age} روز قبل ثبت شده است. "
                        "نتایج هم‌پوشانی را با احتیاط تفسیر کن."
                    )
            if has_holdings and not overlap_pairs.empty:
                st.markdown("**دارایی‌های مشترک بین دو صندوق**")
                show_copyable_table(
                    overlap_pairs.round({"وزن مشترک در دو پرتفوی ٪": 2}),
                    hide_index=True, use_container_width=True
                )
            elif has_holdings:
                st.info("داده پرتفوی موجود است، اما برای محاسبه هم‌پوشانی باید حداقل دو صندوق دارایی قابل‌شناسایی داشته باشند.")
            if has_holdings and not shared_exposures.empty:
                st.markdown("**بزرگ‌ترین مواجهه‌های مشترک در کل سبد**")
                show_copyable_table(
                    shared_exposures.head(15).round(2),
                    hide_index=True, use_container_width=True
                )
                st.caption(
                    "سهم از کل سبد با ضرب وزن هر دارایی در هر صندوق در وزن همان صندوق در سبد محاسبه شده است. "
                    "این عدد جمع مواجهه واقعی از طریق صندوق‌های منتخب را نشان می‌دهد."
                )
            elif has_holdings:
                st.info("اطلاعات کافی برای محاسبه مواجهه دارایی‌های پایه در دسترس نیست.")

            allocated = float(portfolio["سهم پیشنهادی ٪"].sum())
            st.subheader("توزیع سبد پیشنهادی")
            st.caption("وزن گروه‌های دارایی بر اساس الگوی ثابت سطح ریسک تعیین می‌شود. پاسخ‌های پرسشنامه برای تشخیص سطح ریسک و محدودیت انتخاب صندوق‌ها استفاده می‌شوند، نه تغییر درصدهای پایه. اگر گروهی صندوق واجد شرایط نداشته باشد، وزن آن با رعایت ظرفیت و محدودیت‌های سبد میان گروه‌های واجد شرایط بازتوزیع می‌شود.")
            summary = portfolio.copy()
            summary["عنوان نمایشی"] = summary.apply(
                lambda row: (str(row["symbol"]).strip() if pd.notna(row["symbol"]) and str(row["symbol"]).strip()
                             else "نماد ثبت نشده") + " — " + str(row["name"]), axis=1)
            st.success(f"کل سرمایه به‌طور کامل بین صندوق‌های منتخب تخصیص یافته است. مجموع وزن: {allocated:.2f}٪.")
            if result["amount"]:
                st.info("مبالغ هر صندوق سهم نظری از سرمایه‌اند. حداقل سفارش، قیمت روز واحدها و امکان خرید دقیق با این مبلغ در این نسخه کنترل نمی‌شود. پیش از معامله، امکان اجرای سفارش را در سامانه کارگزاری بررسی کن.")

            st.subheader("مقایسه امتیاز معیارهای صندوق‌های منتخب")
            all_details = []
            for _, item in portfolio.iterrows():
                details = score_breakdown(scored, int(item["id"]))
                if not details.empty:
                    label = str(item.get("symbol") or "").strip() or "نماد ثبت نشده"
                    details.insert(0, "صندوق", label)
                    details.insert(1, "نام کامل صندوق", item["name"])
                    all_details.append(details)
            if all_details:
                comparison = pd.concat(all_details, ignore_index=True)
                show_altair_bar(
                    comparison, "معیار", "امتیاز معیار از ۱۰۰",
                    "امتیاز هر معیار از صفر تا صد", color="صندوق"
                )
                show_copyable_table(
                    comparison[["صندوق", "نام کامل صندوق", "معیار", "امتیاز معیار از ۱۰۰",
                                   "وزن پایه ٪", "وزن مؤثر خام ٪", "وزن معیار ٪",
                                   "امتیاز وزنی خام", "سهم در امتیاز نهایی"]].rename(columns={
                    "وزن معیار ٪": "وزن نهایی پس از نرمال‌سازی ٪"
                }).round(2),
                    hide_index=True, use_container_width=True
                )
                st.caption("امتیاز هر معیار به‌صورت نسبی در گروه همتای همان صندوق و با توجه به سبک و صنعت محاسبه شده است. امتیاز نهایی، معیار تناسب بتا با سطح ریسک انتخاب‌شده را نیز در بر می‌گیرد؛ بنابراین ممکن است یک صندوق در دو سطح ریسک امتیاز متفاوتی داشته باشد، اما در تمام بخش‌های یک نتیجه باید دقیقاً یکسان نمایش داده شود.")
                with st.expander("راهنمای معیارها، وزن‌ها و روش امتیازدهی"):
                    st.markdown("""
                    **مقیاس همه معیارها از صفر تا ۱۰۰ است.** امتیازها در مقایسه با صندوق‌های هم‌سبک محاسبه می‌شوند، نه همه صندوق‌ها.

                    | معیار | وزن پایه | روش محاسبه و تفسیر |
                    |---|---:|---|
                    | بازدهی چنددوره‌ای | ۲۵٪ | رتبه نسبی بازدهی در دوره‌های یک‌ساله، شش‌ماهه، سه‌ماهه و ماهانه با وزن‌های ۳۵، ۳۰، ۲۰ و ۱۵ درصد. بازدهی بالاتر امتیاز بیشتری می‌گیرد. |
                    | آلفا | ۱۰٪ | بازده مازاد نسبت به معیار مبنا طبق داده منبع. مقدار بالاتر امتیاز بیشتری می‌گیرد. |
                    | تناسب بتا با ریسک | ۱۰٪ | فاصله بتای صندوق از هدف سطح ریسک. بتای هدف محافظه‌کار ۰٫۵، متوسط ۰٫۸، رشدگرا ۱ و ریسک‌پذیر ۱٫۲ است. |
                    | اندازه دارایی | ۱۰٪ | رتبه نسبی لگاریتم ارزش دارایی صندوق. اندازه بزرگ‌تر امتیاز بیشتری می‌گیرد، اما به‌تنهایی نشانه کیفیت نیست. |
                    | تناسب ترکیب دارایی | ۱۰٪ | فاصله درصد سهام و درآمد ثابت صندوق از ترکیب هدف سطح ریسک. فاصله کمتر امتیاز بیشتری می‌گیرد. |
                    | حباب | ۵٪ | قدرمطلق حباب قیمت. حباب کمتر امتیاز بیشتری می‌گیرد. |
                    | تنوع پرتفوی | ۵٪ | درصد تمرکز در پنج دارایی بزرگ. تمرکز کمتر امتیاز بیشتری می‌گیرد. |

                    **نحوه جمع شدن امتیازها:** امتیاز هر معیار در وزن مؤثر همان معیار ضرب می‌شود. سپس مجموع امتیازهای وزنی بر مجموع وزن معیارهایی که داده معتبر دارند تقسیم می‌شود. تاریخچه قیمت و بازدهی روزانه در این نسخه دریافت و امتیازدهی نمی‌شود.

                    **جدول بالا محاسبه هر صندوق را نشان می‌دهد:** «امتیاز وزنی خام» برابر امتیاز معیار ضربدر وزن مؤثر است. «سهم در امتیاز نهایی» برابر امتیاز وزنی خام تقسیم بر مجموع وزن‌های مؤثر است. جمع ستون سهم نهایی، امتیاز کل صندوق را می‌سازد.

                    **محدودیت مهم:** رتبه نسبی به معنی تضمین بازده نیست. رتبه صندوق‌ها با تغییر ترکیب صندوق‌های هم‌گروه و داده‌های جدید ممکن است تغییر کند. این مدل باید با داده تاریخی و آزمون عملکرد ارزیابی شود.
                    """)

            category_report, fund_report = exclusion_report(
                scored, portfolio, targets, exclude_sector=(risk_level == "محافظه‌کار"),
                conservative=(risk_level == "محافظه‌کار"), risk_level=risk_level,
                experienced=experienced, horizon=q1
            )
            st.subheader("چرا بعضی گروه‌های دارایی وارد سبد نشدند؟")
            st.caption("علت هر گروه بر اساس وزن هدف، تعداد صندوق‌های موجود، پوشش داده، امتیاز معتبر و محدودیت‌های واقعی ساخت سبد محاسبه شده است.")
            show_copyable_table(category_report, hide_index=True, use_container_width=True)
            with st.expander(f"مشاهده دلیل انتخاب‌نشدن صندوق‌ها ({len(fund_report)} صندوق)"):
                if not fund_report.empty:
                    show_copyable_table(fund_report, hide_index=True, use_container_width=True)
                else:
                    st.success("تمام صندوق‌های بررسی‌شده در سبد انتخاب شده‌اند.")
            st.caption(
                "تعداد صندوق‌های سبد محدودیت ثابتی ندارد. حداقل پوشش داده هر صندوق ۳۵٪ و حداقل امتیاز کیفیت ۵۰ از ۱۰۰ است. سقف وزن هر صندوق ۴۰٪ است. "
                "وزن گروه‌های فاقد گزینه مناسب با رعایت سقف هر صندوق میان گروه‌های واجد شرایط توزیع می‌شود. "
                "امتیاز هر صندوق نسبت به صندوق‌های هم‌گروه محاسبه می‌شود."
            )
        if risk_level == "محافظه‌کار" and not portfolio.empty:
            st.info(
                "توجه: الگوی محافظه‌کار نیز بدون ریسک نیست و به معنی تضمین حفظ اصل سرمایه یا محدودماندن افت سرمایه به عدد مشخصی نیست. "
                "اگر افق سرمایه‌گذاری کوتاه یا تحمل افت بسیار پایین باشد، ممکن است این الگوی ثابت با نیاز سرمایه‌گذار سازگار نباشد."
            )
        st.caption("امتیازها نسبی و آزمایشی‌اند و تضمین‌کننده بازده آینده نیستند.")

        st.divider()
        st.subheader("مبنای امتیازدهی هر صندوق منتخب")
        st.caption("در این بخش می‌توانی ببینی امتیاز نهایی هر صندوق دقیقاً از کدام معیارها ساخته شده، هر معیار چه امتیازی گرفته و چه وزنی در محاسبه داشته است.")
        for _, item in portfolio.iterrows():
            fund_label = str(item.get("symbol") or "").strip() or str(item["name"])
            fund_score = final_fund_score(scored, int(item["id"]))
            with st.expander(f'{fund_label} — امتیاز نهایی {fund_score:.1f} از ۱۰۰'):
                fund_details = score_breakdown(scored, int(item["id"]))
                if fund_details.empty:
                    st.info("برای این صندوق جزئیات معیارهای معتبر در دسترس نیست.")
                else:
                    show_copyable_table(
                        fund_details[["معیار", "امتیاز معیار از ۱۰۰", "وزن پایه ٪",
                                      "وزن مؤثر خام ٪", "وزن معیار ٪", "سهم در امتیاز نهایی"]]
                        .rename(columns={
                            "وزن معیار ٪": "وزن نهایی پس از نرمال‌سازی ٪",
                            "سهم در امتیاز نهایی": "سهم از امتیاز کل",
                        }).round(2),
                        hide_index=True, use_container_width=True
                    )
                    st.caption(
                        f'پوشش داده این صندوق {item["پوشش داده ٪"]:.0f}٪ است. '
                        "وزن پایه هر معیار با وزن مؤثر خام و وزن نهایی نرمال‌شده آن جداگانه نمایش داده شده است. "
                        "امتیازها در مقایسه با صندوق‌های هم‌گروه محاسبه می‌شوند."
                    )


elif menu == "مقایسه صندوق‌ها":
    st.markdown("""
    <section class="workspace-heading compact-heading">
      <div><div class="section-kicker">02 / COMPARISON STUDIO</div><h1>تفاوت‌ها را ببین،<br><span>انتخاب آگاهانه‌تری داشته باش.</span></h1>
      <p>صندوق‌های هم‌گروه را انتخاب کن و شاخص‌های مهم آن‌ها را در یک فضای تحلیلی کنار هم قرار بده.</p></div>
      <div class="comparison-art"><div class="compare-bars"><i></i><i></i><i></i><i></i><i></i></div><b>VS</b></div>
    </section>
    <div class="compare-step-label"><span>01</span><div><b>انتخاب صندوق‌ها</b><small>یک دسته‌بندی و حداکثر چهار صندوق</small></div></div>
    """, unsafe_allow_html=True)
    # انتخاب دسته‌بندی بیرون فرم است تا با هر تغییر، فهرست صندوق‌ها تازه شود
    categories = sorted(funds["category_name"].dropna().unique().tolist())
    category = st.selectbox(
"۱. ابتدا دسته‌بندی صندوق را انتخاب کن",
        categories,
        key="compare_category",
     filter_mode=None)
    category_funds = funds[funds["category_name"] == category].copy()
    options = {
        f"{r['symbol'] or 'بدون نماد'} - {r['name']} · کد {int(r['id'])}": int(r["id"])
        for _, r in category_funds.iterrows()
    }
    option_names = list(options)
    st.caption(f"تعداد صندوق‌های این دسته در پایگاه داده: {len(category_funds)}")

    selected = []
    with st.form("compare_selection_form"):
        pick_cols = st.columns(2)
        for number in range(1, 5):
            available = ["— انتخاب صندوق —"] + [
                name for name in option_names if name not in selected
            ]
            with pick_cols[(number - 1) % 2]:
                st.markdown(
                    f'<div class="picker-label">صندوق شماره {number}</div>',
                    unsafe_allow_html=True,
                )
                choice = st.selectbox(
f"انتخاب صندوق {number}",
                    available,
                    key=f"fund_choice_{number}_{category}",
                    label_visibility="collapsed",
                 filter_mode=None)
            if choice != "— انتخاب صندوق —":
                selected.append(choice)
        apply_compare = st.form_submit_button(
            "اعمال انتخاب‌ها و مقایسه",
            type="primary",
            use_container_width=True,
        )

    if apply_compare:
        st.session_state["compare_selection"] = [options[name] for name in selected]

    ids = st.session_state.get("compare_selection", [])
    if ids:
        data = funds[funds["id"].isin(ids)].copy()
        st.markdown('<div class="compare-step-label"><span>02</span><div><b>اتاق مقایسه</b><small>مقایسه داده‌های ثبت‌شده صندوق‌های انتخاب‌شده</small></div></div>', unsafe_allow_html=True)
        st.caption("صندوق‌های انتخاب‌شده: " + "، ".join(
            f"{str(row['symbol']).strip() if pd.notna(row['symbol']) and str(row['symbol']).strip() else 'بدون نماد'} — {row['name']}"
            for _, row in data.iterrows()
        ))
        tab_returns, tab_risk, tab_allocation, tab_flows, tab_portfolio, tab_score, tab_custom, tab_all_data = st.tabs([
            "بازدهی", "ریسک", "ترکیب دارایی", "اندازه و جریان پول",
            "سبد سهام و پرتفوی", "امتیاز صندوق‌ها", "معیار دلخواه", "تمام داده‌ها"
        ])

        with tab_returns:
            st.subheader("مقایسه بازدهی در دوره‌های مختلف")
            ret = data.melt(id_vars=["symbol"], value_vars=[
                "return_1d", "return_week", "return_month", "return_quarter",
                "return_six_month", "return_year"], var_name="دوره", value_name="بازدهی")
            ret["دوره"] = ret["دوره"].map({
                "return_1d": "روزانه", "return_week": "هفتگی", "return_month": "ماهانه",
                "return_quarter": "سه‌ماهه", "return_six_month": "شش‌ماهه", "return_year": "یک‌ساله"
            })
            ret = sort_chart(ret, "دوره", "بازدهی")
            show_altair_bar(ret, "دوره", "بازدهی", "بازدهی صندوق‌های انتخاب‌شده", color="symbol")

        with tab_risk:
            st.subheader("شاخص‌های ریسک و عملکرد")
            risk_cols = ["alpha_pct", "beta", "sector_beta", "price_bubble_pct"]
            risk_names = {
                "alpha_pct": "آلفا", "beta": "بتا",
                "sector_beta": "بتای صنعت", "price_bubble_pct": "حباب قیمتی"
            }
            risk = data[["symbol"] + risk_cols].melt(
                id_vars="symbol", var_name="معیار", value_name="مقدار"
            )
            risk["معیار"] = risk["معیار"].map(risk_names)
            risk = sort_chart(risk, "معیار", "مقدار")
            show_altair_bar(risk, "معیار", "مقدار", "مقایسه شاخص‌های ریسک و عملکرد", color="symbol")

        with tab_allocation:
            st.subheader("ترکیب دارایی صندوق‌ها")
            alloc = data.melt(
                id_vars=["symbol"],
                value_vars=["stock_pct", "bond_pct", "deposit_pct", "cash_pct", "other_pct"],
                var_name="نوع دارایی", value_name="درصد"
            )
            alloc["نوع دارایی"] = alloc["نوع دارایی"].map({
                "stock_pct": "سهام", "bond_pct": "اوراق", "deposit_pct": "سپرده",
                "cash_pct": "وجه نقد", "other_pct": "سایر"
            })
            show_altair_bar(alloc, "symbol", "درصد", "مقایسه ترکیب دارایی صندوق‌ها", color="نوع دارایی")

        with tab_flows:
            st.subheader("اندازه صندوق و گردش پرتفوی")
            size = data[["symbol", "reported_aum", "latest_aum"]].copy()
            size["reported_aum"] = pd.to_numeric(size["reported_aum"], errors="coerce").fillna(size["latest_aum"])
            size = size.dropna(subset=["reported_aum"])
            size["ارزش دارایی (میلیارد تومان)"] = size["reported_aum"] / 10_000_000_000
            show_altair_bar(size, "symbol", "ارزش دارایی (میلیارد تومان)", "ارزش دارایی صندوق‌ها", horizontal=True, sort_order="descending")

            turnover = data[["symbol", "turnover_pct", "gross_turnover_pct"]].melt(
                id_vars="symbol", var_name="معیار", value_name="درصد"
            )
            turnover["معیار"] = turnover["معیار"].map({
                "turnover_pct": "گردش پرتفوی", "gross_turnover_pct": "گردش ناخالص"
            })
            show_altair_bar(turnover, "symbol", "درصد", "گردش پرتفوی", color="معیار")

        with tab_portfolio:
            st.subheader("ترکیب سبد دارایی صندوق‌ها")
            holdings = load_portfolio_holdings(tuple(int(x) for x in ids))
            if holdings.empty:
                st.info("اطلاعات پرتفوی برای صندوق‌های انتخاب‌شده در پایگاه داده موجود نیست.")
            else:
                holdings["وزن در پرتفوی ٪"] = pd.to_numeric(holdings["weight"], errors="coerce")
                holdings["صندوق"] = holdings["fund_symbol"].fillna(holdings["fund_name"])
                holdings["نام دارایی"] = holdings["holding_symbol"].fillna(holdings["holding"])
                holdings["نام دارایی"] = holdings["نام دارایی"].fillna("بدون نام")
                holdings = holdings.dropna(subset=["وزن در پرتفوی ٪"])
                holdings = holdings[holdings["وزن در پرتفوی ٪"] > 0]
                st.caption("برای هر صندوق، ۱۰ سهم با بیشترین وزن در قالب نمودار میله‌ای افقی نمایش داده می‌شود. دارایی‌های خارج از ۱۰ مورد اول در نمودار نمایش داده نمی‌شوند.")

                if holdings.empty:
                    st.info("وزن قابل‌نمایشی برای دارایی‌های پرتفوی صندوق‌های انتخاب‌شده ثبت نشده است.")
                else:
                    # برای هر صندوق یک باکس مستقل می‌سازیم و همه باکس‌ها را در یک ردیف می‌چینیم.
                    fund_groups = list(holdings.groupby("صندوق", sort=False))
                    chart_columns = st.columns(len(fund_groups))
                    for index, (fund_name, fund_holdings) in enumerate(fund_groups):
                        portfolio = (
                            fund_holdings.groupby("نام دارایی", as_index=False)["وزن در پرتفوی ٪"]
                            .sum()
                            .sort_values("وزن در پرتفوی ٪", ascending=False)
                            .head(10)
                        )

                        with chart_columns[index]:
                            with st.container(border=True):
                                st.markdown(f"**{fund_name}**")
                                show_altair_bar(
                                    portfolio, "نام دارایی", "وزن در پرتفوی ٪",
                                    "۱۰ سهم برتر بر اساس وزن", horizontal=True, sort_order="descending"
                                )

                st.subheader("جزئیات دارایی‌های پرتفوی")
                show_copyable_table(
                    holdings[["صندوق", "report_date", "holding", "holding_symbol",
                              "holding_group", "وزن در پرتفوی ٪"]]
                    .rename(columns={"report_date": "تاریخ گزارش", "holding": "نام دارایی",
                                     "holding_symbol": "نماد دارایی", "holding_group": "گروه دارایی"})
                    .sort_values(["صندوق", "وزن در پرتفوی ٪"], ascending=[True, False])
                    .round(3),
                    hide_index=True, use_container_width=True,
                )

        with tab_score:
            st.subheader("امتیاز چندمعیاره")
            with st.form("compare_risk_form"):
                compare_risk_input = st.selectbox(
"سطح ریسک مبنای امتیازدهی",
                    ["محافظه‌کار", "متوسط", "رشدگرا", "ریسک‌پذیر"],
                    index=1, key="compare_risk_input"
                , filter_mode=None)
                apply_risk = st.form_submit_button("به‌روزرسانی امتیازها")
            if apply_risk:
                st.session_state["compare_risk_selected"] = compare_risk_input
            compare_risk = st.session_state.get("compare_risk_selected", "متوسط")
            scored = score_funds(funds, compare_risk)
            scores = data[["id", "symbol"]].merge(
                scored[["id", "امتیاز", "پوشش داده ٪"]], on="id"
            ).sort_values("امتیاز", ascending=False)
            show_altair_bar(scores, "symbol", "امتیاز", "امتیاز کلی صندوق‌ها از ۱۰۰", horizontal=True, sort_order="descending")
            st.markdown("""
            **روش محاسبه امتیاز از ۱۰۰**
            - بازدهی چنددوره‌ای: ۲۵٪ (یک‌ساله ۳۵٪، شش‌ماهه ۳۰٪، سه‌ماهه ۲۰٪ و ماهانه ۱۵٪ از داده‌های موجود)
            - آلفا: ۱۰٪، تناسب بتا با سطح ریسک انتخابی: ۱۰٪
            - اندازه دارایی: ۱۰٪، تناسب ترکیب دارایی: ۱۰٪
            - حباب: ۵٪، تنوع پرتفوی و تمرکز پنج دارایی اول: ۵٪
            
            هر معیار ابتدا به امتیاز صفر تا ۱۰۰ تبدیل می‌شود. رتبه معیارهای بازدهی، آلفا، اندازه دارایی و سایر معیارهای نسبی در گروه همتا محاسبه می‌شود. سپس امتیاز معیارها با وزن مؤثر داده‌های موجود ترکیب و بر مجموع وزن مؤثر تقسیم می‌شود. بنابراین اگر داده یک معیار موجود نباشد، وزن آن از محاسبه همان صندوق کنار گذاشته می‌شود.
            """)
            detail_rows = []
            for _, fund_row in data.iterrows():
                detail = score_breakdown(scored, int(fund_row["id"]))
                if not detail.empty:
                    detail.insert(0, "صندوق", fund_row["symbol"] if pd.notna(fund_row["symbol"]) else fund_row["name"])
                    detail_rows.append(detail)
            if detail_rows:
                st.subheader("ریز محاسبه امتیاز هر صندوق")
                st.caption("«داده‌های ورودی» اعداد خامی هستند که به معیار امتیازدهی وارد شده‌اند. «امتیاز معیار» نتیجه تبدیل آن داده‌ها به مقیاس ۰ تا ۱۰۰ و «سهم در امتیاز نهایی» اثر وزنی آن معیار در امتیاز نهایی است.")
                details_all = pd.concat(detail_rows, ignore_index=True)
                show_copyable_table(
                    details_all[["صندوق", "معیار", "داده‌های ورودی",
                                 "امتیاز معیار از ۱۰۰", "وزن پایه ٪",
                                 "وزن مؤثر خام ٪", "وزن معیار ٪",
                                 "امتیاز وزنی خام", "سهم در امتیاز نهایی"]].round(3),
                    hide_index=True, use_container_width=True,
                )
            else:
                st.info("برای صندوق‌های انتخاب‌شده داده کافی برای ریزمحاسبه امتیاز وجود ندارد.")

        with tab_custom:
            st.subheader("مقایسه دلخواه یک معیار")
            st.caption("یک شاخص را انتخاب کن تا مقدار آن برای همه صندوق‌های انتخاب‌شده کنار هم نمایش داده شود.")
            metric_options = {
                "بازدهی روزانه (٪)": "return_1d",
                "بازدهی هفتگی (٪)": "return_week",
                "بازدهی یک‌ماهه (٪)": "return_month",
                "بازدهی سه‌ماهه (٪)": "return_quarter",
                "بازدهی شش‌ماهه (٪)": "return_six_month",
                "بازدهی یک‌ساله (٪)": "return_year",
                "آلفا (٪)": "alpha_pct", "بتا": "beta", "بتای صنعت": "sector_beta",
                "حباب قیمتی (٪)": "price_bubble_pct", "ارزش دارایی (میلیارد تومان)": "reported_aum",
                "گردش پرتفوی (٪)": "turnover_pct",
                "تمرکز پنج دارایی اول (٪)": "top5_pct",
                "تعداد دارایی‌های پرتفوی": "holding_count",
            }
            available_metrics = {
                label: column for label, column in metric_options.items()
                if column in data.columns and pd.to_numeric(data[column], errors="coerce").notna().any()
            }
            if not available_metrics:
                st.info("برای صندوق‌های انتخاب‌شده، داده‌ای برای مقایسه موجود نیست.")
            else:
                with st.form("compare_metric_form"):
                    chosen_metric_input = st.selectbox(
"معیار موردنظر را انتخاب کن",
                        list(available_metrics), key="compare_metric_input"
                    , filter_mode=None)
                    apply_metric = st.form_submit_button("نمایش نمودار این معیار")
                if apply_metric:
                    st.session_state["compare_metric_selected"] = chosen_metric_input
                chosen_metric = st.session_state.get("compare_metric_selected", chosen_metric_input)
                if chosen_metric not in available_metrics:
                    chosen_metric = next(iter(available_metrics))
                column = available_metrics[chosen_metric]
                chart_data = data[["symbol", column] + (["latest_aum"] if column == "reported_aum" else [])].copy()
                chart_data[column] = pd.to_numeric(chart_data[column], errors="coerce")
                if column == "reported_aum":
                    chart_data[column] = chart_data[column].fillna(chart_data["latest_aum"])
                if column == "reported_aum":
                    chart_data[column] = chart_data[column] / 10_000_000_000
                chart_data = chart_data.dropna(subset=[column])
                if chart_data.empty:
                    st.info("برای این معیار، داده‌ای از صندوق‌های انتخاب‌شده موجود نیست.")
                else:
                    show_altair_bar(
                        chart_data, "symbol", column,
                        f"مقایسه {chosen_metric} صندوق‌های انتخاب‌شده",
                        horizontal=True, sort_order="descending",
                    )
        with tab_all_data:
            st.subheader("تمام داده‌های ثبت‌شده برای صندوق‌های منتخب")
            st.caption("این جدول همه ستون‌هایی را نشان می‌دهد که از اطلاعات صندوق، بازدهی، ریسک، ترکیب دارایی، اندازه دارایی، حباب و گردش پرتفوی در پایگاه داده خوانده می‌شوند.")
            all_data = data.copy()
            all_data.insert(0, "نماد صندوق", all_data["symbol"].fillna("—"))
            show_copyable_table(
                all_data.drop(columns=["symbol"], errors="ignore").round(4),
                hide_index=True, use_container_width=True,
            )

    else:
        st.info("دسته‌بندی و صندوق‌ها را انتخاب کن و دکمه «اعمال انتخاب‌ها» را بزن.")

else:
    st.markdown("""
    <section class="workspace-heading compact-heading">
      <div><div class="section-kicker">03 / FUND INTELLIGENCE</div><h1>هر صندوق،<br><span>یک داستان داده‌ای.</span></h1>
      <p>یک صندوق را انتخاب کن و جزئیات عملکرد، ریسک، دارایی‌ها و پرتفوی آن را در یک پروفایل تحلیلی ببین.</p></div>
      <div class="fund-art"><div class="fund-art-circle">F</div><span>DEEP<br>RESEARCH</span></div>
    </section>
    <div class="compare-step-label"><span>01</span><div><b>انتخاب صندوق برای تحلیل</b><small>جست‌وجو در پایگاه داده صندوق‌ها</small></div></div>
    """, unsafe_allow_html=True)
    categories = sorted(funds["category_name"].dropna().unique().tolist())
    saved_id = st.session_state.get("single_fund_id")
    saved_row = funds[funds["id"] == saved_id] if saved_id is not None else pd.DataFrame()
    default_category = saved_row.iloc[0]["category_name"] if not saved_row.empty else categories[0]
    selected_category = st.selectbox(
"۱. ابتدا دسته‌بندی صندوق را انتخاب کن", categories,
        index=categories.index(default_category), key="single_fund_category",
     filter_mode=None)
    category_funds = funds[funds["category_name"] == selected_category].copy()
    options = {
        f"{r['symbol'] or 'بدون نماد'} - {r['name']}": int(r["id"])
        for _, r in category_funds.iterrows()
    }
    option_names = list(options)
    saved_valid = saved_id in options.values() if saved_id is not None else False
    default_name = next((name for name, fund_id in options.items()
                         if saved_valid and fund_id == saved_id), option_names[0])
    with st.form("single_fund_form"):
        selected_name = st.selectbox(
"۲. صندوق موردنظر را انتخاب کن", option_names,
            index=option_names.index(default_name), key=f"single_fund_choice_{selected_category}"
        , filter_mode=None)
        profile_input = st.selectbox(
"سطح ریسک برای محاسبه امتیاز",
            ["محافظه‌کار", "متوسط", "رشدگرا", "ریسک‌پذیر"],
            index=1, key="single_fund_risk_choice"
        , filter_mode=None)
        show_fund = st.form_submit_button(
            "نمایش تحلیل صندوق", type="primary", use_container_width=True
        )
    if show_fund:
        st.session_state["single_fund_id"] = options[selected_name]
        st.session_state["single_fund_risk"] = profile_input

    if st.session_state.get("single_fund_id") not in options.values():
        st.session_state["single_fund_id"] = options[default_name]
    fund_id = st.session_state["single_fund_id"]
    profile = st.session_state.get("single_fund_risk", "متوسط")
    row = funds[funds["id"] == fund_id].iloc[0]
    symbol_label = str(row["symbol"]).strip() if pd.notna(row["symbol"]) and str(row["symbol"]).strip() else "نماد ثبت نشده"
    st.markdown(f"""
    <section class="single-profile-shell">
      <div class="single-profile-top"><span>FUND PROFILE / تحلیل اختصاصی صندوق</span><span class="profile-live">● داده ذخیره‌شده</span></div>
      <div class="single-profile-main"><div><div class="single-fund-symbol">{symbol_label}</div><div class="single-fund-name">{row["name"]}</div><div class="single-fund-tag">{row["category_name"]}</div></div><div class="single-profile-monogram">F</div></div>
    </section>
    """, unsafe_allow_html=True)

    cols = st.columns(4)
    cols[0].metric("ارزش دارایی (میلیارد تومان)", format_aum_billion(row["reported_aum"] if pd.notna(row["reported_aum"]) else row["latest_aum"]))
    cols[1].metric("بازدهی یک‌ساله", f"{row['return_year']:.2f}٪" if pd.notna(row["return_year"]) else "ناموجود")
    cols[2].metric("بتا", f"{row['beta']:.2f}" if pd.notna(row["beta"]) else "ناموجود")
    cols[3].metric("دسته‌بندی", str(row["category_name"]))

    single_score = score_funds(funds, profile)
    score_row = single_score[single_score["id"] == fund_id].iloc[0]
    score_text = (
        f"{score_row['امتیاز']:.1f} از ۱۰۰"
        if pd.notna(score_row["امتیاز"]) else "داده کافی نیست"
    )
    score_col, coverage_col = st.columns([1, 2])
    score_col.metric("امتیاز چندمعیاره", score_text)
    coverage_col.metric("پوشش معیارهای امتیازدهی", f"{score_row['پوشش داده ٪']:.0f}٪")
    st.markdown('<div class="compare-step-label"><span>03</span><div><b>اتاق تحلیل صندوق</b><small>بازدهی، ترکیب دارایی، ریسک و پرتفوی</small></div></div>', unsafe_allow_html=True)
    st.caption("امتیاز این صندوق نسبت به صندوق‌های هم‌گروه محاسبه شده است، نه نسبت به همه گروه‌های دارایی.")

    tab_returns, tab_allocation, tab_risk, tab_details = st.tabs([
        "📈 بازدهی و قیمت", "🧩 ترکیب دارایی", "⚖️ ریسک و امتیاز", "📂 پرتفوی و مشخصات"
    ])

    with tab_returns:
        st.subheader("بازدهی در دوره‌های مختلف")
        returns = pd.DataFrame({
            "دوره": ["روزانه", "هفتگی", "ماهانه", "سه‌ماهه", "شش‌ماهه", "یک‌ساله"],
            "بازدهی ٪": [
                row["return_1d"], row["return_week"], row["return_month"],
                row["return_quarter"], row["return_six_month"], row["return_year"]
            ]
        })
        show_bar(returns.dropna(), "دوره", "بازدهی ٪", "بازدهی صندوق")

    with tab_allocation:
        st.subheader("ترکیب دارایی صندوق")
        allocation_date = row.get("allocation_date")
        st.caption(
            f"تاریخ آخرین گزارش ترکیب دارایی: {allocation_date}"
            if pd.notna(allocation_date) else "تاریخ گزارش ترکیب دارایی در دسترس نیست."
        )
        allocation = pd.DataFrame({
            "نوع دارایی": ["سهام", "اوراق", "سپرده", "وجه نقد", "سایر"],
            "درصد": [
                row["stock_pct"], row["bond_pct"], row["deposit_pct"],
                row["cash_pct"], row["other_pct"]
            ]
        }).dropna()
        if not allocation.empty:
            allocation = allocation[allocation["درصد"] > 0]
            show_altair_donut(allocation, "نوع دارایی", "درصد", "سهم هر دارایی از کل صندوق")
        else:
            st.info("اطلاعات ترکیب دارایی این صندوق موجود نیست.")

    with tab_risk:
        st.subheader("بررسی امتیاز معیارهای صندوق")
        detail_df = score_breakdown(single_score, fund_id)
        if detail_df.empty:
            st.info("برای این صندوق، داده کافی برای نمایش امتیاز معیارها وجود ندارد.")
        else:
            show_altair_bar(detail_df, "معیار", "امتیاز معیار از ۱۰۰",
                            "امتیاز معیارهای صندوق", horizontal=True, sort_order="descending")
            st.caption(
                "وزن پایه، وزن مؤثر خام و وزن نهایی پس از نرمال‌سازی جداگانه نمایش داده شده‌اند. جمع وزن نهایی معیارها ۱۰۰٪ است."
            )

        metrics = pd.DataFrame({
            "شاخص": ["آلفا", "بتا", "بتای صنعت", "حباب قیمتی"],
            "مقدار": [
                row["alpha_pct"], row["beta"], row["sector_beta"], row["price_bubble_pct"]
            ]
        }).dropna()
        show_bar(metrics, "شاخص", "مقدار", "شاخص‌های ریسک و عملکرد")

    with tab_details:
        st.subheader("دارایی‌ها و سهام داخل پرتفوی")
        with sqlite3.connect(f"file:{DB_PATH.resolve()}?mode=ro", uri=True) as db:
            holdings = pd.read_sql_query("""
                SELECT holding, holding_symbol, holding_group, market_value, weight
                FROM fund_portfolio
                WHERE fund_id=? AND report_date=(
                    SELECT MAX(report_date) FROM fund_portfolio WHERE fund_id=?
                )
                ORDER BY weight DESC
            """, db, params=(fund_id, fund_id))
        if not holdings.empty:
            holdings["نماد"] = holdings["holding_symbol"].fillna("—")
            holdings["وزن در پرتفوی (٪)"] = pd.to_numeric(holdings["weight"], errors="coerce")
            show_altair_bar(holdings.dropna(subset=["وزن در پرتفوی (٪)"]).head(25),
                            "نماد", "وزن در پرتفوی (٪)", "بزرگ‌ترین دارایی‌های پرتفوی",
                            horizontal=True, sort_order="descending")
            st.subheader("فهرست سهام و دارایی‌های ثبت‌شده")
            stock_rows = holdings[holdings["holding_group"].astype(str).str.contains(
                "سهام|stock|equity", case=False, na=False)].copy()
            if not stock_rows.empty:
                show_copyable_table(
                    stock_rows[["holding", "holding_symbol", "weight"]]
                    .rename(columns={"holding": "نام سهم", "holding_symbol": "نماد",
                                     "weight": "وزن در پرتفوی ٪"}).round(2),
                    hide_index=True, use_container_width=True,
                )
            else:
                st.caption("گروه سهام در داده‌های این صندوق مشخص نشده است. فهرست کامل دارایی‌ها:")
                show_copyable_table(
                    holdings[["holding", "holding_symbol", "holding_group", "weight"]]
                    .rename(columns={"holding": "نام دارایی", "holding_symbol": "نماد",
                                     "holding_group": "گروه", "weight": "وزن در پرتفوی ٪"}).round(2),
                    hide_index=True, use_container_width=True,
                )
        else:
            st.info("اطلاعات پرتفوی این صندوق در دیتابیس موجود نیست.")

        st.subheader("مشخصات و اطلاعات تکمیلی")
        details = [
            ("دسته‌بندی ثبت‌شده در Investats", row["category_name"]),
            ("نوع صندوق در داده تکمیلی Investats", row["fund_type_id"]),
            ("مدیر", row["manager"]), ("تاریخ آغاز فعالیت", row["initiation_date"]),
            ("متولی", row["custodian"]), ("ضامن", row["guarantor"]),
            ("حسابرس", row["auditor"]),
            ("گردش پرتفوی ٪", row["turnover_pct"]),
            ("تعداد دارایی‌های پرتفوی", row["holding_count"]),
            ("تمرکز پنج دارایی اول ٪", row["top5_pct"]),
        ]
        for label, value in details:
            if pd.notna(value):
                st.write(f"**{label}:** {value}")

st.divider()
st.caption("منبع داده: Investats API v2 | تحلیل‌ها و امتیازها بر پایه داده‌های ذخیره‌شده در ایران‌فاندز")
