"""ایران‌فاندز: پیشنهاد سبد، مقایسه و بررسی تک‌صندوق."""

import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.io as pio
import streamlit as st

# معرفی مسیر پوشه src پیش از وارد کردن ماژول‌های پروژه
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from iranfunds.recommendation import classify_fund, fund_strategy, fund_peer_group, make_portfolio, score_breakdown, exclusion_report, portfolio_targets, peer_percentile, fund_alternatives, portfolio_overlap, final_fund_score
from iranfunds.database import initialize as initialize_database

# ساخت جدول‌ها و نماهای SQL در صورت نبودن آن‌ها، بدون حذف داده‌های قبلی
initialize_database()

pio.templates["iranfunds"] = pio.templates["plotly_white"]
pio.templates["iranfunds"].layout.font = dict(family="Vazirmatn", size=13, color="#26384d")
pio.templates["iranfunds"].layout.title = dict(x=1, xanchor="right")
pio.templates["iranfunds"].layout.paper_bgcolor = "rgba(0,0,0,0)"
pio.templates["iranfunds"].layout.plot_bgcolor = "rgba(0,0,0,0)"
px.defaults.template = "iranfunds"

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
    SELECT f.id, f.investats_id, f.symbol, f.name, f.category_name,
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
           p.holding_investats_id, p.weight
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


def show_bar(data, x, y, title, color=None, horizontal=False):
    if data.empty or y not in data.columns:
        st.info("برای این نمودار داده کافی وجود ندارد.")
        return
    fig = px.bar(data, x=y if horizontal else x, y=x if horizontal else y,
                 color=color, title=title, orientation="h" if horizontal else "v",
                 text_auto=".2s")
    if horizontal:
        fig.update_layout(yaxis={"categoryorder": "total ascending"})
    else:
        fig.update_layout(xaxis={"categoryorder": "total descending"})
    fig.update_layout(template="iranfunds", height=390, margin=dict(l=20, r=20, t=55, b=30))
    st.plotly_chart(fig, use_container_width=True)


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
        )
        st.form_submit_button("نمایش امتیاز معیارها", type="primary")
    details = score_breakdown(scored, int(chosen))
    if details.empty:
        st.warning("برای این صندوق داده کافی جهت نمایش جزئیات امتیاز وجود ندارد.")
        return
    fig = px.bar(
        details, x="امتیاز معیار از ۱۰۰", y="معیار",
        orientation="h", text_auto=".1f",
        custom_data=["وزن معیار ٪", "سهم در امتیاز نهایی"],
        title="امتیاز هر معیار در مقیاس صفر تا صد",
    )
    fig.update_traces(
        hovertemplate="<b>%{y}</b><br>امتیاز: %{x:.1f}<br>وزن معیار: %{customdata[0]}٪"
        "<br>سهم در امتیاز نهایی: %{customdata[1]:.2f}<extra></extra>"
    )
    fig.update_layout(
        template="plotly_white", height=390, xaxis_range=[0, 100],
        yaxis={"categoryorder": "total ascending"},
        margin=dict(l=20, r=20, t=55, b=25),
    )
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False, "responsive": True})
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
:root{--ink:#17191b;--muted:#777d7e;--paper:#f4f3ee;--white:#fff;--line:#e4e3dc;--lime:#c8f169;--dark:#171b1b;--soft:#ecefe5}
html,body,[data-testid="stAppViewContainer"],[data-testid="stMain"]{font-family:"Vazirmatn",sans-serif!important;background:var(--paper)!important;color:var(--ink)!important}
[data-testid="stMainBlockContainer"]{max-width:1460px!important;padding:18px clamp(13px,3vw,48px) 70px!important;direction:rtl!important}
[data-testid="stSidebar"]{display:none!important}[data-testid="stHeader"]{background:transparent!important}
[data-testid="stToolbar"],#MainMenu,footer{visibility:hidden!important}
[data-testid="stMarkdownContainer"],[data-testid="stWidgetLabel"],[data-testid="stCaptionContainer"],label,p,h1,h2,h3{font-family:"Vazirmatn",sans-serif!important;direction:rtl!important;text-align:right!important}
h1{font-size:clamp(27px,3vw,39px)!important;font-weight:900!important;color:var(--ink)!important;letter-spacing:-1px!important}
h2{font-size:24px!important;font-weight:900!important;color:var(--ink)!important;margin:30px 0 14px!important}
h3{font-size:17px!important;font-weight:850!important;color:var(--ink)!important}
p{line-height:2!important}
[data-testid="stCaptionContainer"] p{color:var(--muted)!important;font-size:12px!important}
.brandbar{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:12px 2px 18px;border-bottom:1px solid #dcdcd3;margin-bottom:20px}
.brandmark{display:flex;align-items:center;gap:11px;font-size:19px;font-weight:900;letter-spacing:-.5px}
.brandicon{width:37px;height:37px;border-radius:12px;background:var(--lime);display:grid;place-items:center;color:#172019;font-size:21px;font-weight:900}
.brandmeta{font-size:11px;color:#777d78;font-weight:700}
.hero-new{position:relative;overflow:hidden;background:var(--dark);color:white;border-radius:27px;padding:34px 38px 31px;margin:0 0 18px;min-height:205px}
.hero-new:after{content:"";position:absolute;width:370px;height:370px;border:1px solid #444d43;border-radius:50%;left:-90px;top:-235px;box-shadow:0 0 0 35px #252c25,0 0 0 70px #202720,0 0 0 105px #1d241e}
.hero-kicker{display:inline-flex;align-items:center;gap:8px;color:var(--lime);font-size:11px;font-weight:800;letter-spacing:.3px}
.hero-kicker:before{content:"";width:7px;height:7px;background:var(--lime);border-radius:50%}
.hero-new h1{color:#fff!important;font-size:clamp(34px,5vw,58px)!important;line-height:1.2!important;margin:13px 0 8px!important;font-weight:900!important;letter-spacing:-1.8px!important}
.hero-new p{color:#b9c1b8!important;font-size:13px!important;max-width:640px;margin:0!important}
.hero-side{position:absolute;left:40px;bottom:32px;color:#c8f169;font-size:11px;font-weight:800;letter-spacing:1px}
.st-key-main_menu{background:#fff!important;border:1px solid #e6e5de!important;border-radius:17px!important;padding:8px!important;margin:0 0 16px!important;box-shadow:0 8px 26px #1b21100b!important}
.st-key-main_menu [role="radiogroup"]{display:flex!important;gap:7px!important;direction:rtl!important}
.st-key-main_menu [role="radio"]{flex:1 1 0!important;justify-content:center!important;min-height:48px!important;border-radius:11px!important;background:transparent!important;border:0!important;color:#666d68!important;font-weight:800!important}
.st-key-main_menu [role="radio"][aria-checked="true"]{background:var(--dark)!important;color:var(--lime)!important;box-shadow:0 5px 12px #1115!important}
.statstrip{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:12px 0 26px}
.statbox{background:#fff;border:1px solid var(--line);border-radius:16px;padding:14px 17px}
.statbox span{display:block;color:#828780;font-size:10px;font-weight:700;margin-bottom:5px}
.statbox strong{display:block;font-size:20px;color:#202522;font-weight:900}
.statbox em{font-style:normal;color:#899087;font-size:10px}
.page-intro{display:flex;align-items:flex-end;justify-content:space-between;gap:20px;padding:6px 2px 17px;margin:0 0 18px;border-bottom:1px solid #deded5}
.page-intro .eyebrow{font-size:10px;color:#81877d;font-weight:900;letter-spacing:.8px}
.page-intro h2{font-size:27px!important;margin:5px 0 3px!important;letter-spacing:-.7px}
.page-intro p{margin:0;color:#7a8079;font-size:12px}
.page-index{background:var(--lime);color:#1b211b;border-radius:12px;padding:11px 15px;font-weight:900;font-size:12px;white-space:nowrap}
[data-testid="stVerticalBlockBorderWrapper"]{border:1px solid #e5e4dc!important;border-radius:19px!important;background:#fff!important;padding:17px 19px!important;box-shadow:0 5px 20px #20251a08!important}
[data-testid="stMetric"]{background:#fff!important;border:1px solid #e7e7df!important;border-radius:15px!important;padding:14px 16px!important;min-height:94px}
[data-testid="stMetricLabel"] p{font-size:11px!important;color:#81877e!important;font-weight:700!important}
[data-testid="stMetricValue"]{font-size:clamp(19px,2vw,27px)!important;color:#202521!important;font-weight:900!important}
[data-testid="stTabs"]{margin:17px 0!important}
[data-testid="stTabs"] [role="tablist"]{display:flex!important;gap:6px!important;padding:7px!important;background:#e9e9e1!important;border-radius:14px!important;flex-wrap:wrap!important}
[data-testid="stTabs"] button[role="tab"]{border:0!important;border-radius:10px!important;background:transparent!important;color:#70766f!important;font-weight:800!important;padding:10px 15px!important}
[data-testid="stTabs"] button[role="tab"][aria-selected="true"]{background:#fff!important;color:#202521!important;box-shadow:0 2px 8px #1111!important}
[data-testid="stSelectbox"] [data-baseweb="select"]>div,[data-testid="stTextInput"] input,[data-testid="stNumberInput"] input,[data-testid="stTextArea"] textarea{min-height:46px!important;border:1px solid #dedfd6!important;border-radius:11px!important;background:#fff!important}
[data-baseweb="popover"],[role="listbox"],[role="option"]{direction:rtl!important;text-align:right!important}
[data-testid="stRadio"] [role="radiogroup"]{direction:rtl!important;gap:7px!important}
[data-testid="stRadio"] [role="radiogroup"] label{border:1px solid #e5e5dd!important;border-radius:11px!important;padding:9px 12px!important;background:#fafaf7!important}
[data-testid="stRadio"] [role="radiogroup"] label:has(input:checked){border-color:#9bbf48!important;background:#f3f9e8!important}
.stButton>button,[data-testid="stFormSubmitButton"] button{min-height:47px!important;border-radius:11px!important;font-family:"Vazirmatn",sans-serif!important;font-weight:850!important}
.stButton>button[kind="primary"],[data-testid="stFormSubmitButton"] button[kind="primary"]{background:#202622!important;color:var(--lime)!important;border:0!important;box-shadow:0 5px 13px #151b171c!important}
[data-testid="stExpander"]{border:1px solid #e5e5dd!important;border-radius:14px!important;background:#fff!important;overflow:hidden!important;margin:8px 0!important}
[data-testid="stExpander"] summary{padding:13px 15px!important;background:#fafaf7!important;font-weight:800!important}
[data-testid="stDataFrame"],[data-testid="stTable"]{border:1px solid #e5e5dd!important;border-radius:13px!important;overflow:hidden!important}
[data-testid="stPlotlyChart"]{border:1px solid #e6e5dd!important;border-radius:17px!important;background:#fff!important;padding:8px!important;margin:9px 0 16px!important}
[data-testid="stPlotlyChart"],.js-plotly-plot,.plot-container{direction:ltr!important}
[data-testid="stAlert"]{border-radius:13px!important;direction:rtl!important}
hr{border-color:#e4e4dc!important}
.wizard-top{background:#202622;border-radius:20px;padding:19px 22px;margin:12px 0 15px;color:#fff}
.wizard-count{font-size:12px;font-weight:900;color:#c8f169;margin-bottom:12px}
.wizard-progress{height:7px;background:#424a40;border-radius:99px;overflow:hidden}
.wizard-progress span{display:block;height:100%;background:#c8f169;border-radius:99px;transition:width .25s ease}
.wizard-hint{font-size:11px;color:#c3c9c0;margin-top:11px}
.wizard-question{font-size:clamp(20px,2.7vw,29px);font-weight:900;line-height:1.8;color:#202622;margin:4px 0 5px}
.wizard-description{font-size:12px;color:#777f75;line-height:2;margin-bottom:19px}
[data-testid="stRadio"] [role="radiogroup"]{display:grid!important;grid-template-columns:1fr 1fr!important;gap:10px!important}
[data-testid="stRadio"] [role="radiogroup"] label{min-height:64px!important;display:flex!important;align-items:center!important;padding:13px 15px!important;background:#f8f9f4!important;border:1px solid #e6e8df!important;border-radius:13px!important;transition:.15s ease!important}
[data-testid="stRadio"] [role="radiogroup"] label:hover{border-color:#9bbf48!important;background:#f3f8e9!important}
[data-testid="stRadio"] [role="radiogroup"] label:has(input:checked){background:#edf6df!important;border:1.5px solid #8eaf3e!important;box-shadow:inset 0 0 0 1px #8eaf3e!important}
.picker-label{font-size:11px;font-weight:900;color:#737b70;margin:4px 0 8px}
.single-fund-hero{position:relative;overflow:hidden;background:linear-gradient(115deg,#202622,#344334);border-radius:22px;padding:24px 27px;color:#fff;margin:12px 0 16px}
.single-fund-hero:after{content:"";position:absolute;width:190px;height:190px;border:1px solid #66715e;border-radius:50%;left:30px;top:-105px;box-shadow:0 0 0 24px #ffffff08,0 0 0 48px #ffffff06}
.single-fund-kicker{font-size:10px;letter-spacing:1px;color:#c8f169;font-weight:900}
.single-fund-symbol{font-size:32px;font-weight:900;margin:8px 0 2px}
.single-fund-name{font-size:13px;color:#d4dbd1}
.single-fund-tag{display:inline-block;margin-top:12px;padding:5px 10px;border-radius:8px;background:#ffffff16;color:#e8f2e2;font-size:10px}
.profile-result{display:flex;align-items:center;justify-content:space-between;gap:15px;flex-wrap:wrap;background:#202622;border-radius:20px;padding:22px 24px;color:white;margin:10px 0 17px}
.profile-eyebrow{font-size:10px;letter-spacing:1px;color:#c8f169;font-weight:900}
.profile-title{font-size:26px;font-weight:900;margin:5px 0}
.profile-subtitle{font-size:11px;color:#c0c7be}
.profile-pill{background:#303a30;border:1px solid #4b5845;border-radius:11px;padding:11px 14px;font-size:12px;font-weight:800;color:#e8f4dc}
[data-testid="stVerticalBlockBorderWrapper"]{padding:21px 23px!important;border-radius:20px!important}
[data-testid="stMetric"]{background:linear-gradient(145deg,#fff,#f8f9f4)!important;border:1px solid #e6e8df!important;border-radius:16px!important}
[data-testid="stTabs"] [role="tablist"]{background:#202622!important;padding:8px!important;border-radius:15px!important}
[data-testid="stTabs"] button[role="tab"]{color:#d2d7cf!important}
[data-testid="stTabs"] button[role="tab"][aria-selected="true"]{background:#c8f169!important;color:#202622!important;box-shadow:none!important}
.stButton>button[kind="primary"]{background:#c8f169!important;color:#202622!important;border:0!important}
.stButton>button[kind="primary"]:hover{background:#b8e45a!important;color:#202622!important}
@media(max-width:760px){[data-testid="stRadio"] [role="radiogroup"]{grid-template-columns:1fr!important}.wizard-top{padding:16px}.wizard-question{font-size:21px}.profile-result{padding:18px}.profile-title{font-size:22px}}
@media(max-width:760px){[data-testid="stMainBlockContainer"]{padding:10px 10px 35px!important}.hero-new{padding:25px 20px!important;min-height:180px;border-radius:20px}.hero-new h1{font-size:38px!important}.hero-side{display:none}.brandmeta{display:none}.statstrip{grid-template-columns:1fr 1fr}.statbox:last-child{grid-column:span 2}.st-key-main_menu [role="radiogroup"]{flex-direction:column!important}.st-key-main_menu [role="radio"]{width:100%!important}.page-intro{align-items:flex-start}.page-intro h2{font-size:22px!important}[data-testid="stHorizontalBlock"]{flex-wrap:wrap!important;gap:9px!important}[data-testid="stHorizontalBlock"]>div{min-width:100%!important;flex:1 1 100%!important}[data-testid="stTabs"] [role="tablist"]{flex-wrap:nowrap!important;overflow-x:auto!important}[data-testid="stTabs"] button[role="tab"]{white-space:nowrap!important}}
</style>
<div class="brandbar"><div class="brandmark"><span class="brandicon">ف</span><span>ایران‌فاندز</span></div><div class="brandmeta">INVESTMENT INTELLIGENCE PLATFORM</div></div>
<div class="hero-new"><div class="hero-kicker">تصمیم‌گیری هوشمند با داده‌های بازار</div><h1>سرمایه‌گذاری،<br>شفاف‌تر از همیشه.</h1><p>صندوق‌ها را کشف و مقایسه کن، عملکرد و ریسک را بسنج و بر پایه داده‌های واقعی، سبد متناسب با خودت بساز.</p><div class="hero-side">DATA · ANALYSIS · INSIGHT</div></div>
""", unsafe_allow_html=True)

funds = load_funds()
if funds.empty:
    st.error("دیتابیس صندوق‌ها پیدا نشد یا اطلاعاتی در آن وجود ندارد.")
    st.stop()

menu = st.radio("بخش موردنظر", [
    "معرفی سبد سرمایه‌گذاری", "مقایسه صندوق‌ها", "مشاهده تک‌صندوق"
], horizontal=True, label_visibility="collapsed", key="main_menu")
updated_at = load_data_updated_at()
if updated_at:
    updated_label = pd.to_datetime(updated_at, utc=True).tz_convert("Asia/Tehran").strftime("%Y/%m/%d - %H:%M")
else:
    updated_label = "ثبت نشده"
st.markdown(f"""
<div class="statstrip">
<div class="statbox"><span>صندوق‌های فعال در پایگاه داده</span><strong>{len(funds):,}</strong><em>پوشش صندوق‌های قابل بررسی</em></div>
<div class="statbox"><span>آخرین همگام‌سازی داده‌ها</span><strong style="font-size:15px">{updated_label}</strong><em>به وقت تهران</em></div>
<div class="statbox"><span>موتور تحلیل</span><strong>Investats v2</strong><em>تحلیل بر پایه داده ذخیره‌شده</em></div>
</div>
""", unsafe_allow_html=True)

if menu == "معرفی سبد سرمایه‌گذاری":
    st.markdown('<div class="page-intro"><div><div class="eyebrow">01 / PORTFOLIO BUILDER</div><h2>سبد مخصوص خودت را بساز</h2><p>با پاسخ به چند پرسش کوتاه، ترکیب پیشنهادی متناسب با سطح ریسک خودت را ببین.</p></div><div class="page-index">ساخت سبد ←</div></div>', unsafe_allow_html=True)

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
        <div class="wizard-top">
          <div class="wizard-count">پرسش {count}</div>
          <div class="wizard-progress"><span style="width:{progress}%"></span></div>
          <div class="wizard-hint">برای ساخت پیشنهاد دقیق‌تر، به ۶ پرسش کوتاه پاسخ بده.</div>
        </div>
        """, unsafe_allow_html=True)
        with st.container(border=True):
            st.markdown(f'<div class="wizard-question">{question}</div><div class="wizard-description">{hint}</div>', unsafe_allow_html=True)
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
        st.divider()
        st.header("نتیجه شخصیت سرمایه‌گذاری تو")
        st.markdown(f"""
        <div class="profile-result">
          <div><div class="profile-eyebrow">YOUR INVESTOR PROFILE</div><div class="profile-title">{result.get("personality", "متعادل و سنجیده")}</div><div class="profile-subtitle">پروفایل سرمایه‌گذاری تو بر اساس پاسخ‌ها آماده شد.</div></div>
          <div class="profile-pill">سطح ریسک: {risk_level}</div>
          <div class="profile-pill">تجربه: {result["experience"]}</div>
        </div>
        """, unsafe_allow_html=True)
        st.info("این نتیجه بر اساس افق زمانی، اولویت‌ها و پاسخ‌های رفتاری تو محاسبه شده است.")
        st.markdown("**چرا به این نتیجه رسیدیم؟**")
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

        st.divider()
        st.header("سبد سرمایه‌گذاری پیشنهادی")
        st.caption("هر صندوق بر اساس امتیاز چندمعیاره و تناسب گروه دارایی انتخاب می‌شود. اگر در یک گروه دو صندوق با امتیاز نزدیک وجود داشته باشد و ظرفیت سبد اجازه دهد، وزن آن گروه بین هر دو تقسیم می‌شود.")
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
            st.markdown("**ترکیب دارایی سبد پیشنهادی**")
            alloc_chart = px.pie(
                pd.DataFrame(allocation_rows).loc[lambda df: df["وزن نهایی ٪"] > 0],
                names="گروه دارایی", values="وزن نهایی ٪", hole=0.68,
                title="سهم هر گروه از کل سبد"
            )
            alloc_chart.update_layout(template="iranfunds", height=390, legend_title_text="")
            alloc_chart.update_traces(textposition="inside", textinfo="percent+label")
            st.plotly_chart(alloc_chart, use_container_width=True)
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
                    cols[0].markdown("### " + (symbol if symbol else "نماد ثبت نشده"))
                    cols[0].caption(str(item["name"]))
                    cols[1].metric("امتیاز نسبی صندوق", f'{display_score:.1f} از ۱۰۰')
                    cols[2].metric("وزن در سبد", f'{item["سهم پیشنهادی ٪"]:.1f}٪')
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
                fig = px.bar(comparison, x="معیار", y="امتیاز معیار از ۱۰۰", color="صندوق",
                             barmode="group", text_auto=".0f",
                             hover_data=["وزن معیار ٪", "سهم در امتیاز نهایی"],
                             title="امتیاز هر معیار از صفر تا صد")
                fig.update_layout(template="iranfunds", height=470, yaxis_range=[0, 100],
                                  margin=dict(l=20, r=20, t=55, b=100))
                fig.update_xaxes(tickangle=-25)
                st.plotly_chart(fig, use_container_width=True)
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
    st.markdown('<div class="page-intro"><div><div class="eyebrow">02 / FUND COMPARISON</div><h2>صندوق‌ها را کنار هم بسنج</h2><p>تا چهار صندوق را از نظر بازدهی، ریسک، ترکیب دارایی و امتیاز مقایسه کن.</p></div><div class="page-index">مقایسه ←</div></div>', unsafe_allow_html=True)
    categories = sorted(funds["category_name"].dropna().unique().tolist())
    with st.form("compare_selection_form"):
        category = st.selectbox("۱. ابتدا دسته‌بندی صندوق را انتخاب کن", categories, key="compare_category")
        group = funds[funds["category_name"] == category].copy()
        options = {f"{r['symbol'] or 'بدون نماد'} - {r['name']}": int(r["id"])
                   for _, r in group.iterrows()}
        labels = list(options)
        selected = []
        pick_cols = st.columns(2)
        for number in range(1, 5):
            available = ["— انتخاب صندوق —"] + [name for name in labels if name not in selected]
            with pick_cols[(number - 1) % 2]:
                st.markdown(f'<div class="picker-label">صندوق شماره {number}</div>', unsafe_allow_html=True)
                choice = st.selectbox(
                    f"انتخاب صندوق {number}", available,
                    key=f"fund_choice_{number}_{category}",
                    label_visibility="collapsed"
                )
            if choice != "— انتخاب صندوق —":
                selected.append(choice)
        apply_compare = st.form_submit_button("اعمال انتخاب‌ها و مقایسه", type="primary", use_container_width=True)

    if apply_compare:
        st.session_state["compare_selection"] = [options[name] for name in selected]

    ids = st.session_state.get("compare_selection", [])
    if ids:
        data = funds[funds["id"].isin(ids)].copy()
        st.caption("صندوق‌های انتخاب‌شده: " + "، ".join(
            f"{str(row['symbol']).strip() if pd.notna(row['symbol']) and str(row['symbol']).strip() else 'بدون نماد'} — {row['name']}"
            for _, row in data.iterrows()
        ))
        tab_returns, tab_risk, tab_allocation, tab_flows, tab_score, tab_custom = st.tabs([
            "بازدهی", "ریسک", "ترکیب دارایی", "اندازه و جریان پول", "امتیاز صندوق‌ها", "معیار دلخواه"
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
            st.plotly_chart(
                px.bar(ret, x="دوره", y="بازدهی", color="symbol", barmode="group",
                       title="بازدهی صندوق‌های انتخاب‌شده"),
                use_container_width=True,
            )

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
            st.plotly_chart(
                px.bar(risk, x="معیار", y="مقدار", color="symbol", barmode="group",
                       title="مقایسه شاخص‌های ریسک و عملکرد"),
                use_container_width=True,
            )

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
            st.plotly_chart(
                px.bar(alloc, x="symbol", y="درصد", color="نوع دارایی",
                       title="مقایسه ترکیب دارایی صندوق‌ها"),
                use_container_width=True,
            )

        with tab_flows:
            st.subheader("اندازه صندوق و گردش پرتفوی")
            size = data[["symbol", "reported_aum"]].dropna().copy()
            st.plotly_chart(px.bar(size, x="symbol", y="reported_aum", title="ارزش دارایی صندوق‌ها"), use_container_width=True)

            turnover = data[["symbol", "turnover_pct", "gross_turnover_pct"]].melt(
                id_vars="symbol", var_name="معیار", value_name="درصد"
            )
            turnover["معیار"] = turnover["معیار"].map({
                "turnover_pct": "گردش پرتفوی", "gross_turnover_pct": "گردش ناخالص"
            })
            st.plotly_chart(
                px.bar(turnover, x="symbol", y="درصد", color="معیار", barmode="group",
                       title="گردش پرتفوی"),
                use_container_width=True,
            )

        with tab_score:
            st.subheader("امتیاز چندمعیاره")
            with st.form("compare_risk_form"):
                compare_risk_input = st.selectbox(
                    "سطح ریسک مبنای امتیازدهی",
                    ["محافظه‌کار", "متوسط", "رشدگرا", "ریسک‌پذیر"],
                    index=1, key="compare_risk_input"
                )
                apply_risk = st.form_submit_button("به‌روزرسانی امتیازها")
            if apply_risk:
                st.session_state["compare_risk_selected"] = compare_risk_input
            compare_risk = st.session_state.get("compare_risk_selected", "متوسط")
            scored = score_funds(funds, compare_risk)
            scores = data[["id", "symbol"]].merge(
                scored[["id", "امتیاز", "پوشش داده ٪"]], on="id"
            ).sort_values("امتیاز", ascending=False)
            st.plotly_chart(
                px.bar(scores, x="symbol", y="امتیاز", text_auto=".1f",
                       title="امتیاز کلی صندوق‌ها از ۱۰۰"),
                use_container_width=True,
            )
            st.caption("امتیازها در مقایسه با صندوق‌های هم‌گروه محاسبه می‌شوند و با تغییر سطح ریسک، معیار تناسب بتا و ترکیب دارایی تغییر می‌کند.")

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
                "حباب قیمتی (٪)": "price_bubble_pct", "ارزش دارایی": "reported_aum",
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
                    )
                    apply_metric = st.form_submit_button("نمایش نمودار این معیار")
                if apply_metric:
                    st.session_state["compare_metric_selected"] = chosen_metric_input
                chosen_metric = st.session_state.get("compare_metric_selected", chosen_metric_input)
                if chosen_metric not in available_metrics:
                    chosen_metric = next(iter(available_metrics))
                column = available_metrics[chosen_metric]
                chart_data = data[["symbol", column]].copy()
                chart_data[column] = pd.to_numeric(chart_data[column], errors="coerce")
                chart_data = chart_data.dropna(subset=[column])
                if chart_data.empty:
                    st.info("برای این معیار، داده‌ای از صندوق‌های انتخاب‌شده موجود نیست.")
                else:
                    fig = px.bar(
                        chart_data, x="symbol", y=column, text_auto=".3s",
                        title=f"مقایسه {chosen_metric} صندوق‌های انتخاب‌شده"
                    )
                    fig.update_layout(
                        template="iranfunds", height=420,
                        xaxis_title="صندوق", yaxis_title=chosen_metric,
                        xaxis={"categoryorder": "total descending"},
                        margin=dict(l=20, r=20, t=60, b=35)
                    )
                    st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("دسته‌بندی و صندوق‌ها را انتخاب کن و دکمه «اعمال انتخاب‌ها» را بزن.")

else:
    st.markdown('<div class="page-intro"><div><div class="eyebrow">03 / DEEP DIVE</div><h2>زیر ذره‌بین یک صندوق</h2><p>عملکرد، ریسک، دارایی‌ها و پرتفوی صندوق منتخب را دقیق‌تر بررسی کن.</p></div><div class="page-index">تحلیل صندوق ←</div></div>', unsafe_allow_html=True)
    options = {
        f"{r['symbol'] or 'بدون نماد'} - {r['name']}": int(r["id"])
        for _, r in funds.iterrows()
    }
    option_names = list(options)
    saved_id = st.session_state.get("single_fund_id", next(iter(options.values())))
    default_name = next(
        (name for name, fund_id in options.items() if fund_id == saved_id),
        option_names[0]
    )
    with st.form("single_fund_form"):
        selected_name = st.selectbox(
            "صندوق موردنظر را انتخاب کن", option_names,
            index=option_names.index(default_name), key="single_fund_choice"
        )
        profile_input = st.selectbox(
            "سطح ریسک برای محاسبه امتیاز",
            ["محافظه‌کار", "متوسط", "رشدگرا", "ریسک‌پذیر"],
            index=1, key="single_fund_risk_choice"
        )
        show_fund = st.form_submit_button(
            "نمایش تحلیل صندوق", type="primary", use_container_width=True
        )
    if show_fund:
        st.session_state["single_fund_id"] = options[selected_name]
        st.session_state["single_fund_risk"] = profile_input

    fund_id = st.session_state.get("single_fund_id", next(iter(options.values())))
    profile = st.session_state.get("single_fund_risk", "متوسط")
    row = funds[funds["id"] == fund_id].iloc[0]
    symbol_label = str(row["symbol"]).strip() if pd.notna(row["symbol"]) and str(row["symbol"]).strip() else "نماد ثبت نشده"
    st.markdown(f"""
    <div class="single-fund-hero">
      <div class="single-fund-kicker">FUND PROFILE / تحلیل اختصاصی صندوق</div>
      <div class="single-fund-symbol">{symbol_label}</div>
      <div class="single-fund-name">{row["name"]}</div>
      <div class="single-fund-tag">{row["category_name"]}</div>
    </div>
    """, unsafe_allow_html=True)

    cols = st.columns(4)
    cols[0].metric("ارزش دارایی", f"{row['reported_aum']:,.0f}" if pd.notna(row["reported_aum"]) else "ناموجود")
    cols[1].metric("بازدهی یک‌ساله", f"{row['return_year']:.2f}٪" if pd.notna(row["return_year"]) else "ناموجود")
    cols[2].metric("بتا", f"{row['beta']:.2f}" if pd.notna(row["beta"]) else "ناموجود")
    cols[3].metric("دسته‌بندی", str(row["category_name"]))

    single_score = score_funds(funds, profile)
    score_row = single_score[single_score["id"] == fund_id].iloc[0]
    score_text = (
        f"{score_row['امتیاز']:.1f} از ۱۰۰"
        if pd.notna(score_row["امتیاز"]) else "داده کافی نیست"
    )
    st.metric("امتیاز چندمعیاره", score_text)
    st.caption(f"پوشش معیارهای امتیازدهی: {score_row['پوشش داده ٪']:.0f}٪")
    st.caption("امتیاز این صندوق نسبت به صندوق‌های هم‌گروه محاسبه شده است، نه نسبت به همه گروه‌های دارایی.")

    tab_returns, tab_allocation, tab_risk, tab_details = st.tabs([
        "بازدهی و قیمت", "ترکیب دارایی", "ریسک و امتیاز", "پرتفوی و مشخصات"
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
            st.plotly_chart(
                px.bar(allocation, x="نوع دارایی", y="درصد",
                       title="ترکیب دارایی صندوق"),
                use_container_width=True
            )
        else:
            st.info("اطلاعات ترکیب دارایی این صندوق موجود نیست.")

    with tab_risk:
        st.subheader("بررسی امتیاز معیارهای صندوق")
        detail_df = score_breakdown(single_score, fund_id)
        if detail_df.empty:
            st.info("برای این صندوق، داده کافی برای نمایش امتیاز معیارها وجود ندارد.")
        else:
            detail_fig = px.bar(
                detail_df, x="امتیاز معیار از ۱۰۰", y="معیار",
                orientation="h", text_auto=".1f",
                custom_data=["وزن معیار ٪", "سهم در امتیاز نهایی"],
                title="امتیاز هر معیار در مقیاس صفر تا صد",
            )
            detail_fig.update_traces(
                hovertemplate="<b>%{y}</b><br>امتیاز: %{x:.1f}<br>وزن معیار: %{customdata[0]}٪"
                "<br>سهم در امتیاز نهایی: %{customdata[1]:.2f}<extra></extra>"
            )
            detail_fig.update_layout(
                template="iranfunds", height=390, xaxis_range=[0, 100],
                yaxis={"categoryorder": "total ascending"},
            )
            st.plotly_chart(detail_fig, use_container_width=True)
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
        st.subheader("۱۰ دارایی بزرگ پرتفوی")
        with sqlite3.connect(f"file:{DB_PATH.resolve()}?mode=ro", uri=True) as db:
            holdings = pd.read_sql_query("""
                SELECT holding, holding_symbol, holding_group, market_value, weight
                FROM fund_portfolio
                WHERE fund_id=? AND report_date=(
                    SELECT MAX(report_date) FROM fund_portfolio WHERE fund_id=?
                )
                ORDER BY weight DESC LIMIT 10
            """, db, params=(fund_id, fund_id))
        if not holdings.empty:
            st.plotly_chart(
                px.bar(
                    holdings, x="holding_symbol", y="weight",
                    hover_data=["holding", "holding_group", "market_value"],
                    title="وزن دارایی‌های بزرگ در پرتفوی"
                ),
                use_container_width=True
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
