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

from iranfunds.recommendation import classify_fund, make_portfolio, score_breakdown, exclusion_report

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
@st.cache_data
def load_funds():
    if not DB_PATH.exists():
        return pd.DataFrame()
    query = """
    SELECT f.id, f.investats_id, f.symbol, f.name, f.category_name,
           f.manager, f.latest_aum,
           meta.initiation_date, meta.custodian, meta.guarantor, meta.auditor, meta.fund_type_id,
           live.updated_at AS live_updated_at,
           COALESCE(live.return_1d * 100, hist.return_1d) AS return_1d,
           COALESCE(live.return_week, hist.return_week, hist.return_7d) AS return_week,
           COALESCE(live.return_month, hist.return_month, hist.return_30d) AS return_month,
           COALESCE(live.return_quarter, hist.return_quarter, hist.return_90d) AS return_quarter,
           COALESCE(live.return_six_month, hist.return_six_month, hist.return_180d) AS return_six_month,
           COALESCE(live.return_year, hist.return_year, hist.return_365d) AS return_year,
           risk.alpha_pct, risk.beta, sector.beta AS sector_beta,
           alloc.stock_pct, alloc.bond_pct, alloc.deposit_pct,
           alloc.cash_pct, alloc.other_pct, alloc.top5_pct,
           aum.aum AS reported_aum, aum.net_fund_flow,
           bubble.bubble_pct AS price_bubble_pct,
           turnover.turnover_pct, turnover.gross_turnover_pct,
           turnover.purchases, turnover.sales, turnover.net_purchases,
           portfolio.holding_count, portfolio.portfolio_weight,
           flow.individual_cash_flow, flow.individual_buy_value,
           flow.individual_sell_value,
           metal.total_bubble AS metal_total_bubble
    FROM funds f
    LEFT JOIN fund_metadata meta ON meta.fund_id = f.id
    LEFT JOIN asset_returns_live live ON live.asset_id = f.investats_id
    LEFT JOIN (
        SELECT r.* FROM asset_returns r
        JOIN (SELECT asset_id, MAX(return_date) d FROM asset_returns GROUP BY asset_id) x
        ON x.asset_id = r.asset_id AND x.d = r.return_date
    ) hist ON hist.asset_id = f.investats_id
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
    LEFT JOIN asset_cash_flows_live flow ON flow.asset_id=f.investats_id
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


@st.cache_data
def load_history():
    if not DB_PATH.exists():
        return pd.DataFrame()
    with sqlite3.connect(f"file:{DB_PATH.resolve()}?mode=ro", uri=True) as db:
        return pd.read_sql_query(
            "SELECT asset_id, return_date, close, return_1d FROM asset_returns ORDER BY asset_id, return_date",
            db,
        )


def fund_class(row):
    return classify_fund(row)


def risk_metrics(funds, history):
    result = {}
    for _, row in funds.iterrows():
        part = history[history["asset_id"] == row["investats_id"]]
        daily = pd.to_numeric(part["return_1d"], errors="coerce").dropna()
        prices = pd.to_numeric(part["close"], errors="coerce").dropna()
        vol = daily.std() if len(daily) >= 60 else np.nan
        dd = ((prices / prices.cummax() - 1).min() * 100) if len(prices) >= 60 else np.nan
        result[row["id"]] = {"نوسان تاریخی": vol, "بیشترین افت ٪": dd}
    return pd.DataFrame.from_dict(result, orient="index")


@st.cache_data
def score_funds(funds, history, risk_level):
    data = funds.copy().set_index("id")
    data["نوع دارایی"] = [fund_class(row) for _, row in data.iterrows()]
    data = data.join(risk_metrics(funds, history))
    total = pd.Series(0.0, index=data.index)
    weight_sum = pd.Series(0.0, index=data.index)

    def add_score(values, weight, label, higher=True):
        values = pd.to_numeric(values, errors="coerce")
        grouped = values.groupby(data["نوع دارایی"])
        ranked = (grouped.rank(pct=True) if higher
                  else grouped.rank(ascending=False, pct=True)) * 100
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
        ranked = pd.to_numeric(data[column], errors="coerce").groupby(data["نوع دارایی"]).rank(pct=True) * 100
        returns.loc[ranked.notna()] += ranked.dropna() * weight
        return_weights.loc[ranked.notna()] += weight
    # وزن بازدهی متناسب با تعداد/پوشش دوره‌های موجود است؛ یک دوره تنها
    # نباید به‌تنهایی تمام وزن ۲۵ درصدی این معیار را دریافت کند.
    add_score(returns / return_weights.replace(0, np.nan),
              25 * return_weights, "امتیاز بازدهی")

    add_score(data["نوسان تاریخی"], 15, "امتیاز نوسان", False)
    add_score(data["بیشترین افت ٪"], 10, "امتیاز افت")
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
    targets = {"محافظه‌کار": (15, 45), "متوسط": (30, 30),
               "رشدگرا": (50, 15), "ریسک‌پذیر": (60, 5)}
    stock_target, fixed_target = targets[risk_level]
    fit = 100 - ((stock - stock_target).abs() + (fixed - fixed_target).abs()) / 2
    add_score(fit.clip(0, 100), 10, "امتیاز ترکیب دارایی")

    bubble = pd.to_numeric(data["price_bubble_pct"], errors="coerce")
    bubble = bubble.fillna(pd.to_numeric(data["metal_total_bubble"], errors="coerce"))
    add_score(bubble.abs(), 5, "امتیاز حباب", False)
    add_score(data["top5_pct"], 5, "امتیاز تنوع", False)

    data["امتیاز"] = total / weight_sum.replace(0, np.nan)
    data["پوشش داده ٪"] = weight_sum
    return data.reset_index()


def portfolio_targets(risk_level, inflation_hedge, horizon, experienced=False,
                     priority=None, behavior=None, max_loss=None, experience=None):
    """وزن اولیه را از پاسخ‌های واقعی پرسش‌نامه و بودجه ریسک محاسبه می‌کند."""
    h = {"کمتر از ۶ ماه": 0.0, "۶ تا ۱۲ ماه": 0.25, "۱ تا ۳ سال": 0.65, "بیش از ۳ سال": 1.0}.get(horizon, 0.25)
    p = {"اصل پولم کمتر در معرض نوسان باشد": 0.0, "قدرت خریدم تا حد ممکن حفظ شود": 0.30,
         "رشد مناسب با ریسک قابل‌کنترل می‌خواهم": 0.65, "برای بیشترین رشد بلندمدت، نوسان را می‌پذیرم": 1.0}.get(priority, 0.35)
    b = {"احتمالاً می‌فروشم تا بیشتر ضرر نکنم": 0.0, "بخشی را نقد می‌کنم تا خیالم راحت‌تر شود": 0.30,
         "فعلاً نگه می‌دارم و علت افت را بررسی می‌کنم": 0.70,
         "اگر دلیل بنیادی عوض نشده باشد، حتی ممکن است اضافه کنم": 1.0}.get(behavior, 0.35)
    d = {"کمتر از ۵ درصد": 0.0, "۵ تا ۱۰ درصد": 0.30, "۱۰ تا ۲۰ درصد": 0.70, "بیش از ۲۰ درصد": 1.0}.get(max_loss, 0.3)
    e = {"تجربه جدی ندارم و بیشتر پس‌انداز نقدی داشته‌ام": 0.0,
         "بیشتر طلا، ارز یا سپرده بانکی داشته‌ام": 0.2,
         "صندوق‌ها یا بورس را تجربه کرده‌ام": 0.6,
         "چند دوره صعود و افت بازار را تجربه کرده‌ام و سبد متنوع داشته‌ام": 1.0}.get(experience, 0.0)
    capacity = 0.20*h + 0.20*p + 0.25*b + 0.25*d + 0.10*e
    risk_budget = 5 + 75*capacity
    if horizon == "کمتر از ۶ ماه": risk_budget = min(risk_budget, 12)
    if behavior == "احتمالاً می‌فروشم تا بیشتر ضرر نکنم": risk_budget = min(risk_budget, 15)
    if max_loss == "کمتر از ۵ درصد": risk_budget = min(risk_budget, 8)
    elif max_loss == "۵ تا ۱۰ درصد": risk_budget = min(risk_budget, 35)
    if priority == "اصل پولم کمتر در معرض نوسان باشد": risk_budget = min(risk_budget, 20)
    if not experienced: risk_budget = min(risk_budget, 55)

    hedge = {"کم": 0.20, "متوسط": 0.35, "زیاد": 0.50}.get(inflation_hedge, 0.35)
    gold = risk_budget * hedge
    growth = risk_budget - gold
    equity_share = 0.45 + 0.30*capacity
    equity = growth * equity_share
    mixed = growth * (1-equity_share) * 0.65
    commodities = growth * (1-equity_share) * 0.35
    targets = {"درآمد ثابت": 100-risk_budget, "طلا": gold, "نقره": commodities*0.35,
               "سایر کالایی": commodities*0.65, "سهامی": equity, "مختلط": mixed,
               "سهامی اهرمی": 0.0}
    if experienced and horizon == "بیش از ۳ سال" and risk_budget >= 65:
        leveraged = min(8.0, max(0.0, (risk_budget-60)*0.4))
        targets["سهامی"] -= leveraged
        targets["سهامی اهرمی"] = leveraged
    total = sum(targets.values())
    return {k: v*100/total for k, v in targets.items()}


def sort_chart(data, category, value):
    """مرتب‌سازی دسته‌ها بر اساس بیشترین مقدار قدرمطلق."""
    if data.empty or category not in data.columns or value not in data.columns:
        return data
    order = (data.assign(_sort=pd.to_numeric(data[value], errors="coerce").abs())
             .groupby(category)["_sort"].max().sort_values(ascending=False).index.tolist())
    data = data.copy()
    data[category] = pd.Categorical(data[category], categories=order, ordered=True)
    return data.sort_values(category)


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
    st.dataframe(
        details[["معیار", "امتیاز معیار از ۱۰۰", "وزن پایه ٪", "وزن مؤثر خام ٪",
                  "وزن معیار ٪", "سهم در امتیاز نهایی"]]
        .rename(columns={
            "امتیاز معیار از ۱۰۰": "امتیاز از ۱۰۰",
            "وزن معیار ٪": "وزن نهایی پس از نرمال‌سازی ٪",
            "سهم در امتیاز نهایی": "امتیاز نهاییِ حاصل",
        }).round(2),
        hide_index=True, use_container_width=True,
    )
    final_score = scored.loc[scored["id"] == chosen, "امتیاز"].iloc[0]
    st.caption(
        f"امتیاز نهایی این صندوق {final_score:.1f} از ۱۰۰ است. "
        "وزن معیارهای فاقد داده حذف و وزن معیارهای موجود متناسب‌سازی شده است."
    )


st.set_page_config(page_title="ایران‌فاندز", page_icon="📊", layout="wide")
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Vazirmatn:wght@400;500;600;700;800&display=swap');
:root { color-scheme: light; }
html, body, [data-testid="stAppViewContainer"], [data-testid="stMain"] {
    font-family: "Vazirmatn", sans-serif !important;
    background: #f3f6fb;
}
[data-testid="stMainBlockContainer"] {
    max-width: 1240px !important;
    padding: 1.8rem 2rem 3.5rem !important;
    direction: rtl !important;
}
[data-testid="stSidebar"] { display: none !important; }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stMarkdownContainer"], [data-testid="stWidgetLabel"],
[data-testid="stCaptionContainer"], label, p, h1, h2, h3 {
    direction: rtl !important;
    text-align: right !important;
    font-family: "Vazirmatn", sans-serif !important;
}
h1 { color:#142b49 !important; font-weight:800 !important; letter-spacing:-.5px; }
h2, h3 { color:#1d3b5b !important; font-weight:700 !important; }
.hero {
    position:relative; overflow:hidden;
    padding:30px 36px; margin:0 0 25px;
    border-radius:24px; color:#fff;
    background:linear-gradient(115deg,#102743 0%,#19496b 58%,#23788a 100%);
    box-shadow:0 14px 34px rgba(19,49,78,.15);
}
.hero:after {
    content:""; position:absolute; width:230px; height:230px;
    border:1px solid rgba(255,255,255,.12); border-radius:50%;
    left:-55px; top:-105px; box-shadow:0 0 0 28px rgba(255,255,255,.035),0 0 0 58px rgba(255,255,255,.025);
}
.hero h1 { color:#fff !important; font-size:30px; margin:0 0 7px; }
.hero p { color:#e1edf6; margin:0; font-size:14px; }
.hero small { color:#b7d5e4; font-weight:700; }
[data-testid="stVerticalBlockBorderWrapper"] {
    border:1px solid #dce5ef !important; border-radius:16px !important;
    background:#fff !important; padding:14px 18px !important;
    box-shadow:0 4px 14px rgba(20,48,78,.035);
}
[data-testid="stRadio"] div[role="radiogroup"] {
    direction:rtl !important; display:flex; flex-wrap:wrap; gap:9px !important;
}
[data-testid="stRadio"] div[role="radiogroup"] label {
    direction:rtl !important; text-align:right !important;
    border:1px solid #d9e3ed !important; border-radius:12px !important;
    padding:9px 13px !important; background:#f8fafc !important;
    min-height:40px; margin:2px !important;
}
[data-testid="stRadio"] div[role="radiogroup"] label:has(input:checked) {
    border:1.5px solid #277b8c !important;
    background:#eaf5f6 !important; color:#123e52 !important;
}
[data-testid="stSelectbox"] [data-baseweb="select"] > div {
    min-height:44px; direction:rtl !important; text-align:right !important;
    border-radius:11px !important; border-color:#cbd8e5 !important;
    background:#fff !important;
}
[data-baseweb="popover"], [role="listbox"], [role="option"] {
    direction:rtl !important; text-align:right !important;
}
[data-testid="stMetric"] {
    background:#fff; border:1px solid #dce5ef; border-radius:15px;
    padding:14px 16px; box-shadow:0 4px 14px rgba(20,48,78,.04);
    direction:rtl; text-align:right;
}
[data-testid="stMetricLabel"], [data-testid="stMetricValue"] { text-align:right !important; }
[data-testid="stTabs"] [role="tablist"] {
    direction:rtl !important; gap:8px; border-bottom:1px solid #e0e8f0;
}
[data-testid="stTabs"] button[role="tab"] {
    border-radius:11px 11px 0 0 !important; padding:10px 16px !important;
    color:#476078 !important; font-weight:700 !important;
}
[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {
    color:#fff !important; background:#194d6c !important;
}
[data-testid="stPlotlyChart"] {
    background:#fff; border:1px solid #e2e9f0; border-radius:16px;
    padding:7px; overflow:hidden;
}
[data-testid="stPlotlyChart"], .js-plotly-plot, .plot-container { direction:ltr !important; }
[data-testid="stAlert"] { direction:rtl; text-align:right; border-radius:13px; }
.stButton > button, [data-testid="stFormSubmitButton"] button {
    font-family:"Vazirmatn",sans-serif !important;
    border-radius:12px !important; min-height:44px;
    font-weight:700 !important;
}
.stButton > button[kind="primary"], [data-testid="stFormSubmitButton"] button[kind="primary"] {
    background:linear-gradient(110deg,#17496c,#247b89) !important;
    border:0 !important; color:#fff !important;
}
hr { border-color:#dfe7ef !important; }
/* طراحی یکپارچه‌تر داشبورد و کنترل‌ها */
[data-testid="stAppViewContainer"] {
    background: radial-gradient(circle at 8% 2%, #e8f1f8 0, transparent 26%), #f4f7fb !important;
}
[data-testid="stMainBlockContainer"] { max-width: 1320px !important; }
.st-key-main_menu {
    background:#fff; border:1px solid #dce6ef; border-radius:16px;
    padding:10px 14px; margin:4px 0 24px;
    box-shadow:0 6px 20px rgba(20,48,78,.045);
}
.st-key-main_menu [role="radiogroup"] { justify-content:space-between; }
.st-key-main_menu [role="radio"] {
    border:1px solid transparent !important; border-radius:11px !important;
    padding:10px 16px !important; background:#f4f7fa !important;
    font-weight:700 !important; min-height:42px;
}
.st-key-main_menu [role="radio"][aria-checked="true"] {
    background:#173f60 !important; color:#fff !important;
    border-color:#173f60 !important; box-shadow:0 4px 10px rgba(23,63,96,.18);
}
[data-testid="stVerticalBlockBorderWrapper"] {
    border-color:#dce5ef !important; border-radius:18px !important;
    box-shadow:0 7px 22px rgba(20,48,78,.045) !important;
}
[data-testid="stPlotlyChart"] {
    border-radius:18px !important; border-color:#e1e9f1 !important;
    box-shadow:0 5px 16px rgba(20,48,78,.035);
}
[data-testid="stDataFrame"] {
    border:1px solid #e1e9f1; border-radius:14px; overflow:hidden;
}
[data-testid="stFormSubmitButton"] button {
    background:#e9f2f7 !important; color:#164565 !important;
    border:1px solid #cbdce8 !important;
}
[data-testid="stFormSubmitButton"] button:hover {
    background:#dcecf4 !important; border-color:#8fb4c9 !important;
}
[data-testid="stCaptionContainer"] p { color:#66788b !important; line-height:1.9 !important; }
@media (max-width: 700px) {
    [data-testid="stHorizontalBlock"] { flex-wrap:wrap !important; }
    [data-testid="stHorizontalBlock"] > div {
        min-width:100% !important; width:100% !important; flex:1 1 100% !important;
    }
    [data-testid="stMainBlockContainer"] { padding:1rem .8rem 2rem !important; }
    .hero { padding:23px 20px; border-radius:18px; }
    .hero h1 { font-size:25px; }
    [data-testid="stVerticalBlockBorderWrapper"] { padding:11px 12px !important; }
}
</style>
<div class="hero"><small>سامانه تحلیل صندوق‌های سرمایه‌گذاری</small>
<h1>ایران‌فاندز</h1>
<p>مقایسه دقیق، ارزیابی ریسک و ساخت سبد متناسب با نیاز سرمایه‌گذار</p></div>
""", unsafe_allow_html=True)

funds = load_funds()
if funds.empty:
    st.error("دیتابیس صندوق‌ها پیدا نشد یا اطلاعاتی در آن وجود ندارد.")
    st.stop()

history = load_history()
menu = st.radio("بخش موردنظر", [
    "معرفی سبد سرمایه‌گذاری", "مقایسه صندوق‌ها", "مشاهده تک‌صندوق"
], horizontal=True, label_visibility="collapsed", key="main_menu")
st.caption(f"📊 {len(funds):,} صندوق در پایگاه داده")

if menu == "معرفی سبد سرمایه‌گذاری":
    st.title("ساخت سبد پیشنهادی")
    st.write("شش سؤال درباره افق زمانی، ظرفیت تحمل زیان، رفتار در افت بازار و ترجیح حفظ قدرت خرید.")

    with st.form("portfolio_form"):
        left_col, right_col = st.columns(2, gap="large")
        with left_col:
            with st.container(border=True):
                st.markdown("### 🧭 ۱. برای چه مدتی قصد سرمایه‌گذاری داری؟")
                st.caption("مدت سرمایه‌گذاری یکی از عوامل اصلی در تعیین ترکیب دارایی‌ها و میزان ریسک قابل‌پذیرش است.")
                q1 = st.radio("افق زمانی", ["کمتر از ۶ ماه", "۶ تا ۱۲ ماه", "۱ تا ۳ سال", "بیش از ۳ سال"], horizontal=True, key="q1", label_visibility="collapsed")
            with st.container(border=True):
                st.markdown("### 🎯 ۲. مهم‌ترین اولویت تو چیست؟")
                st.caption("در تعارض میان آرامش، حفظ قدرت خرید و رشد سرمایه، کدام برایت مهم‌تر است؟")
                q2 = st.radio("اولویت اصلی", ["اصل پولم کمتر در معرض نوسان باشد", "قدرت خریدم تا حد ممکن حفظ شود", "رشد مناسب با ریسک قابل‌کنترل می‌خواهم", "برای بیشترین رشد بلندمدت، نوسان را می‌پذیرم"], horizontal=False, key="q2", label_visibility="collapsed")
            with st.container(border=True):
                st.markdown("### 🌊 ۳. اگر سرمایه‌ات در چند هفته ۱۵ درصد افت کند، چه می‌کنی؟")
                st.caption("به واکنش واقعی خودت فکر کن، نه تصمیمی که در شرایط آرام می‌گیری.")
                q3 = st.radio("واکنش به افت", ["احتمالاً می‌فروشم تا بیشتر ضرر نکنم", "بخشی را نقد می‌کنم تا خیالم راحت‌تر شود", "فعلاً نگه می‌دارم و علت افت را بررسی می‌کنم", "اگر دلیل بنیادی عوض نشده باشد، حتی ممکن است اضافه کنم"], horizontal=False, key="q3", label_visibility="collapsed")
            with st.container(border=True):
                st.markdown("### 📉 ۴. حداکثر افت موقت سبدت را تا چه اندازه می‌توانی تحمل کنی؟")
                st.caption("این سؤال ظرفیت مالی تحمل زیان را می‌سنجد، نه واکنش احساسی تو هنگام افت بازار.")
                q7 = st.radio("حداکثر افت قابل تحمل", ["کمتر از ۵ درصد", "۵ تا ۱۰ درصد", "۱۰ تا ۲۰ درصد", "بیش از ۲۰ درصد"], horizontal=False, key="q7", label_visibility="collapsed")
        with right_col:
            with st.container(border=True):
                st.markdown("### 🛡️ ۵. در برابر افزایش سریع هزینه‌های زندگی چه رویکردی داری؟")
                st.caption("حفظ قدرت خرید مهم است، اما دارایی‌های ضدتورمی هم می‌توانند نوسان داشته باشند.")
                q5 = st.radio("رویکرد در برابر تورم", ["ثبات و نوسان کمتر برایم مهم‌تر است", "بخشی را کم‌ریسک نگه می‌دارم و بخشی را پوشش تورمی می‌دهم", "سهم قابل‌توجهی را به دارایی‌های ضدتورمی اختصاص می‌دهم", "برای حفظ قدرت خرید، نوسان زیاد طلا و سهام را هم می‌پذیرم"], horizontal=False, key="q5", label_visibility="collapsed")
            with st.container(border=True):
                st.markdown("### 🧠 ۶. تجربه‌ات از سرمایه‌گذاری چقدر است؟")
                st.caption("تجربه به‌تنهایی ریسک‌پذیری را تعیین نمی‌کند، اما در توضیح پیچیدگی پیشنهاد کمک می‌کند.")
                q6 = st.radio("تجربه سرمایه‌گذاری", ["تجربه جدی ندارم و بیشتر پس‌انداز نقدی داشته‌ام", "بیشتر طلا، ارز یا سپرده بانکی داشته‌ام", "صندوق‌ها یا بورس را تجربه کرده‌ام", "چند دوره صعود و افت بازار را تجربه کرده‌ام و سبد متنوع داشته‌ام"], horizontal=False, key="q6", label_visibility="collapsed")
        amount_input = st.number_input(
            "مبلغ سرمایه‌گذاری به تومان", min_value=1, value=None, step=1000,
            format="%d", key="amount_input", placeholder="مبلغ را به تومان وارد کن",
            help="وارد کردن مبلغ سرمایه‌گذاری الزامی است. این کادر فقط مقدار عددی می‌پذیرد."
        )
        if amount_input is not None and amount_input > 0:
            st.caption(f"مبلغ با جداکننده سه‌رقمی: {amount_input:,.0f} تومان")
        submitted = st.form_submit_button("تحلیل پاسخ‌ها و معرفی سبد", type="primary", use_container_width=True)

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
        scored = score_funds(funds, history, risk_level)
        portfolio, missing = make_portfolio(
            scored, targets, exclude_sector=(risk_level == "محافظه‌کار"),
            conservative=(risk_level == "محافظه‌کار"),
            redistribute_missing=True
        )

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
                            (rec_id, int(item["id"]), rank, float(item["امتیاز"]),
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
            f"نگاه به تورم: {q5}. این پاسخ ترکیب دارایی‌های پوشش‌دهنده تورم را تغییر می‌دهد.",
            f"تجربه سرمایه‌گذاری: {q6}. این پاسخ در تعیین مجاز بودن صندوق‌های پیچیده و اهرمی اثر دارد.",
        ]

        st.session_state["portfolio_result"] = {
            "risk_level": risk_level, "personality": personality, "reasons": reasons,
            "targets": targets, "scored": scored, "portfolio": portfolio,
            "missing": missing, "amount": amount, "experience": experience,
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
        cols = st.columns(3)
        cols[0].metric("شخصیت سرمایه‌گذاری", result.get("personality", "متعادل و سنجیده"))
        cols[1].metric("سطح ریسک‌پذیری", risk_level)
        cols[2].metric("تجربه سرمایه‌گذاری", result["experience"])
        st.info("این نتیجه بر اساس افق زمانی، اولویت‌ها و پاسخ‌های رفتاری تو محاسبه شده است.")
        st.markdown("**چرا به این نتیجه رسیدیم؟**")
        for reason in result.get("reasons", []):
            st.write("• " + reason)
        st.markdown(
            "**راهبرد پیشنهادی:** ترکیب دارایی‌ها بر اساس سطح ریسک، افق سرمایه‌گذاری و ترجیح حفظ قدرت خرید تنظیم شده است. "
            "درآمد ثابت برای کاهش نوسان است و لزوماً هم‌پای تورم رشد نمی‌کند. افزایش سهم طلا و سهام می‌تواند پوشش تورمی را بیشتر کند، "
            "اما نوسان و احتمال زیان کوتاه‌مدت را نیز بالا می‌برد."
        )
        leverage_weight = targets.get("سهامی اهرمی", 0)
        if leverage_weight > 0:
            st.caption(f"سقف هدف صندوق‌های سهامی اهرمی در این پیشنهاد: {leverage_weight:.1f}٪. این گروه فقط برای سرمایه‌گذار باتجربه و افق زمانی بلندتر فعال می‌شود.")
        else:
            st.caption("در این پیشنهاد سهمی برای صندوق‌های اهرمی در نظر گرفته نشده است؛ افق زمانی، سطح ریسک یا تجربه سرمایه‌گذاری برای پذیرش ریسک اهرم کافی نیست.")

        st.divider()
        st.header("سبد سرمایه‌گذاری پیشنهادی")
        st.caption("هر صندوق بر اساس امتیاز چندمعیاره و تناسب گروه دارایی انتخاب می‌شود. اگر در یک گروه دو صندوق با امتیاز نزدیک وجود داشته باشد و ظرفیت سبد اجازه دهد، وزن آن گروه بین هر دو تقسیم می‌شود.")
        if portfolio.empty:
            st.warning("با داده‌های فعلی، صندوق واجد شرایط کافی برای ساخت سبد پیدا نشد.")
        else:
            if "ذخیره شد" in result["save_message"]:
                st.success(result["save_message"])
            else:
                st.warning(result["save_message"])

            for _, item in portfolio.iterrows():
                with st.container(border=True):
                    cols = st.columns([3, 1, 1])
                    symbol = str(item.get("symbol") or "").strip()
                    cols[0].markdown("### " + (symbol if symbol else "نماد ثبت نشده"))
                    cols[0].caption(str(item["name"]))
                    cols[1].metric("امتیاز نسبی صندوق", f'{item["امتیاز"]:.1f} از ۱۰۰')
                    cols[2].metric("وزن در سبد", f'{item["سهم پیشنهادی ٪"]:.1f}٪')
                    st.caption(f'دسته‌بندی ثبت‌شده در Investats: {item["category_name"] or "نامشخص"}')
                    st.caption(f'گروه تحلیلی ایران‌فاندز: {item["نوع دارایی"]} | پوشش داده: {item["پوشش داده ٪"]:.0f}٪')
                    if item["نوع دارایی"] == "سهامی اهرمی":
                        st.warning("این صندوق اهرمی است و می‌تواند در افت بازار زیان شدیدتری ایجاد کند. وزن آن در سبد محدود شده است.")
                    same_group = portfolio[portfolio["نوع دارایی"] == item["نوع دارایی"]]
                    group_weight = float(same_group["سهم پیشنهادی ٪"].sum())
                    if len(same_group) == 1 and group_weight > 35:
                        st.warning("وزن این گروه روی یک صندوق متمرکز شده است؛ صندوق هم‌گروه دوم با امتیاز نزدیک یا ظرفیت کافی برای انتخاب وجود نداشته است.")
                    details = score_breakdown(scored, int(item["id"]))
                    if not details.empty:
                        strongest = details.sort_values("امتیاز معیار از ۱۰۰", ascending=False).head(3)
                        st.markdown("**سه معیار با امتیاز بالاتر:**")
                        st.write("، ".join(f'{r["معیار"]} ({r["امتیاز معیار از ۱۰۰"]:.0f})' for _, r in strongest.iterrows()))
                    if result["amount"]:
                        st.caption(f'مبلغ پیشنهادی تقریبی: {item["سهم پیشنهادی ٪"] * result["amount"] / 100:,.0f} تومان')

            allocated = float(portfolio["سهم پیشنهادی ٪"].sum())
            st.subheader("توزیع سبد پیشنهادی")
            st.caption("وزن هر گروه از پاسخ‌های سرمایه‌گذار می‌آید. اگر گزینه واجد شرایط کافی نباشد، بخش تخصیص‌نیافته نقد می‌ماند و به‌اجبار به گروه پرریسک‌تر منتقل نمی‌شود. صندوق اهرمی فقط برای سرمایه‌گذار باتجربه و افق بلندمدت بررسی می‌شود.")
            summary = portfolio.copy()
            summary["عنوان نمایشی"] = summary.apply(
                lambda row: (str(row["symbol"]).strip() if pd.notna(row["symbol"]) and str(row["symbol"]).strip()
                             else "نماد ثبت نشده") + " — " + str(row["name"]), axis=1)
            if allocated < 99.99:
                summary = pd.concat([summary, pd.DataFrame([{"عنوان نمایشی": "وجه نقد تخصیص‌نیافته", "سهم پیشنهادی ٪": 100 - allocated}])], ignore_index=True)
            weight_fig = px.pie(summary, names="عنوان نمایشی", values="سهم پیشنهادی ٪", hole=0.58,
                                title="سهم هر صندوق و وجه نقد از کل سرمایه")
            weight_fig.update_traces(textposition="inside", textinfo="label+percent")
            weight_fig.update_layout(template="iranfunds", height=390)
            st.plotly_chart(weight_fig, use_container_width=True)
            if allocated < 99.99:
                unallocated = 100 - allocated
                cash_amount = unallocated * result["amount"] / 100 if result["amount"] else 0
                cash_text = f" (حدود {cash_amount:,.0f} تومان)" if cash_amount else ""
                st.info(
                    f"{unallocated:.1f}٪ سرمایه{cash_text} نقد و تخصیص‌نیافته باقی می‌ماند؛ "
                    "چون گزینه واجد شرایط و سازگار با سطح ریسک کافی وجود ندارد. این مبلغ به دارایی پرنوسان منتقل نمی‌شود."
                )
            else:
                st.success("تمام وزن هدف قابل‌تخصیص بین صندوق‌های منتخب توزیع شده است.")
            if result["amount"] and result["amount"] < 500000:
                st.info("مبالغ نمایش‌داده‌شده سهم نظری هر صندوق‌اند. حداقل سفارش و امکان خرید با این مبلغ در این نسخه از داده‌ها کنترل نمی‌شود.")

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
                st.dataframe(
                    comparison[["صندوق", "نام کامل صندوق", "معیار", "امتیاز معیار از ۱۰۰",
                                   "وزن پایه ٪", "وزن مؤثر خام ٪", "وزن معیار ٪",
                                   "امتیاز وزنی خام", "سهم در امتیاز نهایی"]].rename(columns={
                    "وزن معیار ٪": "وزن نهایی پس از نرمال‌سازی ٪"
                }).round(2),
                    hide_index=True, use_container_width=True
                )
                st.caption("امتیاز هر معیار به‌صورت نسبی در گروه دارایی همان صندوق محاسبه شده است. به‌دلیل تفاوت گروه‌ها، مقایسه مستقیم امتیاز نهایی صندوق‌های طلا و سهامی به معنی مقایسه هم‌جنس نیست.")
                st.caption("نوسان تاریخی و بیشترین افت فقط با حداقل ۶۰ روز معاملاتی محاسبه می‌شوند؛ اگر تاریخچه کوتاه‌تر باشد، این دو معیار در امتیاز نهایی وارد نمی‌شوند.")
                with st.expander("راهنمای معیارها، وزن‌ها و روش امتیازدهی"):
                    st.markdown("""
                    **مقیاس همه معیارها از صفر تا ۱۰۰ است.** امتیازها در مقایسه با صندوق‌های هم‌گروه محاسبه می‌شوند، نه همه صندوق‌ها.

                    | معیار | وزن پایه | روش محاسبه و تفسیر |
                    |---|---:|---|
                    | بازدهی چنددوره‌ای | ۲۵٪ | رتبه نسبی بازدهی در دوره‌های یک‌ساله، شش‌ماهه، سه‌ماهه و ماهانه با وزن‌های ۳۵، ۳۰، ۲۰ و ۱۵ درصد. بازدهی بالاتر امتیاز بیشتری می‌گیرد. |
                    | نوسان تاریخی | ۱۵٪ | انحراف معیار بازدهی روزانه در تاریخچه موجود. نوسان کمتر امتیاز بیشتری می‌گیرد. حداقل ۶۰ روز معاملاتی لازم است. |
                    | بیشترین افت | ۱۰٪ | بیشترین افت قیمت از قله قبلی در تاریخچه. افت کمتر و نزدیک‌تر به صفر بهتر است. حداقل ۶۰ روز معاملاتی لازم است. |
                    | آلفا | ۱۰٪ | بازده مازاد نسبت به معیار مبنا طبق داده منبع. مقدار بالاتر امتیاز بیشتری می‌گیرد. |
                    | تناسب بتا با ریسک | ۱۰٪ | فاصله بتای صندوق از هدف سطح ریسک. بتای هدف محافظه‌کار ۰٫۵، متوسط ۰٫۸، رشدگرا ۱ و ریسک‌پذیر ۱٫۲ است. |
                    | اندازه دارایی | ۱۰٪ | رتبه نسبی لگاریتم ارزش دارایی صندوق. اندازه بزرگ‌تر امتیاز بیشتری می‌گیرد، اما به‌تنهایی نشانه کیفیت نیست. |
                    | تناسب ترکیب دارایی | ۱۰٪ | فاصله درصد سهام و درآمد ثابت صندوق از ترکیب هدف سطح ریسک. فاصله کمتر امتیاز بیشتری می‌گیرد. |
                    | حباب | ۵٪ | قدرمطلق حباب قیمت. حباب کمتر امتیاز بیشتری می‌گیرد. |
                    | تنوع پرتفوی | ۵٪ | درصد تمرکز در پنج دارایی بزرگ. تمرکز کمتر امتیاز بیشتری می‌گیرد. |

                    **نحوه جمع شدن امتیازها:** امتیاز هر معیار در وزن مؤثر همان معیار ضرب می‌شود. سپس مجموع امتیازهای وزنی بر مجموع وزن معیارهایی که داده معتبر دارند تقسیم می‌شود. بنابراین اگر داده یک معیار موجود نباشد، وزن آن حذف و وزن معیارهای موجود متناسب می‌شود.

                    **جدول بالا محاسبه هر صندوق را نشان می‌دهد:** «امتیاز وزنی خام» برابر امتیاز معیار ضربدر وزن مؤثر است. «سهم در امتیاز نهایی» برابر امتیاز وزنی خام تقسیم بر مجموع وزن‌های مؤثر است. جمع ستون سهم نهایی، امتیاز کل صندوق را می‌سازد.

                    **محدودیت مهم:** رتبه نسبی به معنی تضمین بازده نیست. رتبه صندوق‌ها با تغییر ترکیب صندوق‌های هم‌گروه و داده‌های جدید ممکن است تغییر کند. این مدل باید با داده تاریخی و آزمون عملکرد ارزیابی شود.
                    """)

            category_report, fund_report = exclusion_report(
                scored, portfolio, targets, exclude_sector=(risk_level == "محافظه‌کار"),
                conservative=(risk_level == "محافظه‌کار")
            )
            st.subheader("چرا بعضی گروه‌های دارایی وارد سبد نشدند؟")
            st.caption("علت هر گروه بر اساس وزن هدف، تعداد صندوق‌های موجود، پوشش داده، امتیاز معتبر و محدودیت‌های واقعی ساخت سبد محاسبه شده است.")
            st.dataframe(category_report, hide_index=True, use_container_width=True)
            with st.expander(f"مشاهده دلیل انتخاب‌نشدن صندوق‌ها ({len(fund_report)} صندوق)"):
                if not fund_report.empty:
                    st.dataframe(fund_report, hide_index=True, use_container_width=True)
                else:
                    st.success("تمام صندوق‌های بررسی‌شده در سبد انتخاب شده‌اند.")
            st.caption(
                "سبد حداکثر ۵ صندوق دارد، حداقل پوشش داده هر صندوق ۳۵٪ و حداقل امتیاز کیفیت ۵۰ از ۱۰۰ است. سقف وزن هر صندوق ۴۰٪ است. "
                "وزن گروه‌های فاقد گزینه یا ظرفیت کافی به گروه پرریسک‌تر منتقل نمی‌شود و نقد تخصیص‌نیافته می‌ماند. "
                "امتیاز هر صندوق نسبت به صندوق‌های هم‌گروه محاسبه می‌شود."
            )
        if risk_level == "محافظه‌کار":
            st.info(
                "به‌دلیل افق کوتاه یا ظرفیت تحمل افت پایین، وزن دارایی‌های نوسانی محدود شده است. "
                "اگر گروهی صندوق واجد شرایط یا ظرفیت کافی نداشته باشد، وزن آن به‌صورت نقد تخصیص‌نیافته باقی می‌ماند و به گروه پرنوسان‌تر منتقل نمی‌شود."
            )
        st.caption("امتیازها نسبی و آزمایشی‌اند و تضمین‌کننده بازده آینده نیستند.")

        st.divider()
        st.subheader("مبنای امتیازدهی هر صندوق منتخب")
        st.caption("در این بخش می‌توانی ببینی امتیاز نهایی هر صندوق دقیقاً از کدام معیارها ساخته شده، هر معیار چه امتیازی گرفته و چه وزنی در محاسبه داشته است.")
        for _, item in portfolio.iterrows():
            fund_label = str(item.get("symbol") or "").strip() or str(item["name"])
            with st.expander(f'{fund_label} — امتیاز نهایی {item["امتیاز"]:.1f} از ۱۰۰'):
                fund_details = score_breakdown(scored, int(item["id"]))
                if fund_details.empty:
                    st.info("برای این صندوق جزئیات معیارهای معتبر در دسترس نیست.")
                else:
                    st.dataframe(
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
    st.title("مقایسه جامع صندوق‌ها")
    categories = sorted(funds["category_name"].dropna().unique().tolist())
    with st.form("compare_selection_form"):
        category = st.selectbox("۱. ابتدا دسته‌بندی صندوق را انتخاب کن", categories, key="compare_category")
        group = funds[funds["category_name"] == category].copy()
        options = {f"{r['symbol'] or 'بدون نماد'} - {r['name']}": int(r["id"])
                   for _, r in group.iterrows()}
        labels = list(options)
        selected = []
        for number in range(1, 5):
            available = ["— انتخاب صندوق —"] + [name for name in labels if name not in selected]
            choice = st.selectbox(
                f"انتخاب صندوق {number}", available,
                key=f"fund_choice_{number}_{category}"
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
            scored_all = score_funds(funds, history, "متوسط")
            hist_metrics = data[["symbol"]].copy().merge(
                scored_all[["symbol", "نوسان تاریخی", "بیشترین افت ٪"]],
                on="symbol", how="left"
            )
            hist_long = hist_metrics.melt(
                id_vars="symbol", var_name="معیار", value_name="درصد"
            )
            st.plotly_chart(
                px.bar(hist_long, x="symbol", y="درصد", color="معیار", barmode="group",
                       title="نوسان و بیشترین افت تاریخی"),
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
            st.subheader("اندازه و جریان نقدینگی")
            size = data[["symbol", "reported_aum", "net_fund_flow", "individual_cash_flow"]].melt(
                id_vars="symbol", var_name="معیار", value_name="مقدار"
            )
            size["معیار"] = size["معیار"].map({
                "reported_aum": "ارزش دارایی", "net_fund_flow": "جریان خالص صندوق",
                "individual_cash_flow": "جریان پول حقیقی"
            })
            st.plotly_chart(
                px.bar(size, x="symbol", y="مقدار", color="معیار", barmode="group",
                       title="ارزش دارایی و جریان نقدینگی"),
                use_container_width=True,
            )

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

            trade_data = data[["symbol", "purchases", "sales", "net_purchases"]].melt(
                id_vars="symbol", var_name="معیار", value_name="مبلغ"
            )
            trade_data["معیار"] = trade_data["معیار"].map({
                "purchases": "خرید صندوق", "sales": "فروش صندوق",
                "net_purchases": "خالص خرید صندوق"
            })
            st.plotly_chart(
                px.bar(trade_data, x="symbol", y="مبلغ", color="معیار", barmode="group",
                       title="خرید و فروش صندوق‌ها"),
                use_container_width=True,
            )

            assets = data[["symbol", "latest_aum", "reported_aum"]].melt(
                id_vars="symbol", var_name="معیار", value_name="ارزش"
            )
            assets["معیار"] = assets["معیار"].map({
                "latest_aum": "آخرین ارزش دارایی", "reported_aum": "ارزش دارایی گزارش‌شده"
            })
            st.plotly_chart(
                px.bar(assets, x="symbol", y="ارزش", color="معیار", barmode="group",
                       title="مقایسه ارزش دارایی صندوق‌ها"),
                use_container_width=True,
            )

            flows = data[["symbol", "individual_cash_flow", "individual_buy_value",
                          "individual_sell_value"]].melt(
                id_vars="symbol", var_name="معیار", value_name="مقدار"
            )
            flows["معیار"] = flows["معیار"].map({
                "individual_cash_flow": "جریان خالص حقیقی",
                "individual_buy_value": "خرید حقیقی", "individual_sell_value": "فروش حقیقی"
            })
            st.plotly_chart(
                px.bar(flows, x="symbol", y="مقدار", color="معیار", barmode="group",
                       title="جریان خرید و فروش حقیقی"),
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
            scored = score_funds(funds, history, compare_risk)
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
                "جریان خالص صندوق": "net_fund_flow", "گردش پرتفوی (٪)": "turnover_pct",
                "خالص خرید صندوق": "net_purchases", "جریان پول حقیقی": "individual_cash_flow",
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
    st.title("تحلیل یک صندوق")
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
    st.subheader(str(row["symbol"]).strip() if pd.notna(row["symbol"]) and str(row["symbol"]).strip() else "نماد ثبت نشده")
    st.caption(str(row["name"]))

    cols = st.columns(2)
    with cols[0]:
        st.metric("دسته‌بندی", str(row["category_name"]))
        st.metric(
            "ارزش دارایی",
            f"{row['reported_aum']:,.0f}" if pd.notna(row["reported_aum"]) else "ناموجود"
        )
    with cols[1]:
        st.metric(
            "بازدهی یک‌ساله",
            f"{row['return_year']:.2f}٪" if pd.notna(row["return_year"]) else "ناموجود"
        )
        st.metric("بتا", f"{row['beta']:.2f}" if pd.notna(row["beta"]) else "ناموجود")

    single_score = score_funds(funds, history, profile)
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
        price_history = history[history["asset_id"] == row["investats_id"]].copy()
        if not price_history.empty:
            price_history["close"] = pd.to_numeric(price_history["close"], errors="coerce")
            price_history = price_history.dropna(subset=["close"])
            if not price_history.empty:
                st.plotly_chart(
                    px.line(price_history, x="return_date", y="close",
                            title="روند قیمت ثبت‌شده صندوق"),
                    use_container_width=True
                )
        else:
            st.info("تاریخچه قیمت برای این صندوق در دیتابیس موجود نیست.")

    with tab_allocation:
        st.subheader("ترکیب دارایی صندوق")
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
            ("حسابرس", row["auditor"]), ("جریان خالص صندوق", row["net_fund_flow"]),
            ("جریان پول حقیقی", row["individual_cash_flow"]),
            ("گردش پرتفوی ٪", row["turnover_pct"]),
            ("تعداد دارایی‌های پرتفوی", row["holding_count"]),
            ("تمرکز پنج دارایی اول ٪", row["top5_pct"]),
        ]
        for label, value in details:
            if pd.notna(value):
                st.write(f"**{label}:** {value}")

st.divider()
st.caption("منبع داده: Investats API v2 | تحلیل‌ها و امتیازها بر پایه داده‌های ذخیره‌شده در ایران‌فاندز")
