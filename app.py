"""ایران‌فاندز: پیشنهاد سبد، مقایسه و بررسی تک‌صندوق."""

import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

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
           meta.initiation_date, meta.custodian, meta.guarantor, meta.auditor,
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
    name = str(row.get("category_name") or "")
    if any(x in name for x in ["نقره", "silver"]):
        return "نقره"
    if any(x in name for x in ["طلا", "سکه", "gold"]):
        return "طلا"
    if any(x in name for x in ["کالایی", "کالا", "commodity"]):
        return "سایر کالایی"
    if any(x in name for x in ["درآمد ثابت", "اوراق", "ثابت"]):
        return "درآمد ثابت"
    if "مختلط" in name:
        return "مختلط"
    if any(x in name for x in ["سهام", "اهرم", "شاخصی", "بخشی"]):
        return "سهامی"
    stock = pd.to_numeric(row.get("stock_pct"), errors="coerce")
    fixed_values = [pd.to_numeric(row.get(k), errors="coerce") for k in ["bond_pct", "deposit_pct"]]
    fixed = sum(value for value in fixed_values if pd.notna(value))
    if fixed >= 55:
        return "درآمد ثابت"
    if pd.notna(stock) and stock >= 50:
        return "سهامی"
    return "مختلط"


def risk_metrics(funds, history):
    result = {}
    for _, row in funds.iterrows():
        part = history[history["asset_id"] == row["investats_id"]]
        daily = pd.to_numeric(part["return_1d"], errors="coerce").dropna()
        prices = pd.to_numeric(part["close"], errors="coerce").dropna()
        vol = daily.std() if len(daily) >= 5 else np.nan
        dd = ((prices / prices.cummax() - 1).min() * 100) if len(prices) >= 5 else np.nan
        result[row["id"]] = {"نوسان تاریخی": vol, "بیشترین افت ٪": dd}
    return pd.DataFrame.from_dict(result, orient="index")


def score_funds(funds, history, risk_level):
    data = funds.copy().set_index("id")
    risk = risk_metrics(funds, history)
    data = data.join(risk)
    total = pd.Series(0.0, index=data.index)
    weight_sum = pd.Series(0.0, index=data.index)

    def add_score(values, weight, higher=True):
        values = pd.to_numeric(values, errors="coerce")
        ranked = values.rank(pct=True) * 100 if higher else values.rank(ascending=False, pct=True) * 100
        total.loc[ranked.notna()] += ranked.dropna() * weight
        weight_sum.loc[ranked.notna()] += weight

    returns = pd.Series(0.0, index=data.index)
    return_weights = pd.Series(0.0, index=data.index)
    for column, weight in {"return_year": .35, "return_six_month": .30,
                           "return_quarter": .20, "return_month": .15}.items():
        ranked = pd.to_numeric(data[column], errors="coerce").rank(pct=True) * 100
        returns.loc[ranked.notna()] += ranked.dropna() * weight
        return_weights.loc[ranked.notna()] += weight
    add_score(returns / return_weights.replace(0, np.nan), 25)
    add_score(data["نوسان تاریخی"], 15, False)
    add_score(data["بیشترین افت ٪"], 10)
    add_score(data["alpha_pct"], 10)

    beta_targets = {"محافظه‌کار": .5, "متوسط": .8, "رشدگرا": 1.0, "ریسک‌پذیر": 1.2}
    beta = pd.to_numeric(data["beta"], errors="coerce")
    beta = beta.where(beta.abs() <= 3)
    add_score((100 - (beta - beta_targets[risk_level]).abs() * 50).clip(0, 100), 10)

    aum = pd.to_numeric(data["reported_aum"], errors="coerce").fillna(data["latest_aum"])
    add_score(aum.clip(lower=0).apply(lambda x: np.log1p(x) if pd.notna(x) else np.nan), 10)

    stock = pd.to_numeric(data["stock_pct"], errors="coerce")
    fixed = pd.to_numeric(data["bond_pct"], errors="coerce") + pd.to_numeric(data["deposit_pct"], errors="coerce")
    targets = {"محافظه‌کار": (15, 45), "متوسط": (30, 30),
               "رشدگرا": (50, 15), "ریسک‌پذیر": (60, 5)}
    stock_target, fixed_target = targets[risk_level]
    fit = 100 - ((stock - stock_target).abs() + (fixed - fixed_target).abs()) / 2
    add_score(fit.clip(0, 100), 10)
    add_score(pd.to_numeric(data["price_bubble_pct"], errors="coerce").abs(), 5, False)
    add_score(data["top5_pct"], 5, False)
    data["امتیاز"] = total / weight_sum.replace(0, np.nan)
    data["پوشش داده ٪"] = weight_sum
    data["نوع دارایی"] = [fund_class(row) for _, row in data.iterrows()]
    return data.reset_index()


def portfolio_targets(risk_level, inflation_hedge, horizon, liquidity):
    targets = {
        "محافظه‌کار": {"درآمد ثابت": 45, "طلا": 15, "نقره": 3, "سایر کالایی": 2, "سهامی": 15, "مختلط": 20},
        "متوسط": {"درآمد ثابت": 30, "طلا": 18, "نقره": 4, "سایر کالایی": 3, "سهامی": 30, "مختلط": 15},
        "رشدگرا": {"درآمد ثابت": 15, "طلا": 15, "نقره": 3, "سایر کالایی": 2, "سهامی": 50, "مختلط": 15},
        "ریسک‌پذیر": {"درآمد ثابت": 5, "طلا": 15, "نقره": 3, "سایر کالایی": 2, "سهامی": 60, "مختلط": 15},
    }[risk_level].copy()

    # پوشش تورم ایران: با افزایش تمایل به پوشش تورم، وزن طلا و سهام بیشتر می‌شود.
    if inflation_hedge == "زیاد":
        shift = min(10, targets["درآمد ثابت"])
        targets["درآمد ثابت"] -= shift
        targets["طلا"] += shift * .6
        targets["سهامی"] += shift * .4
    elif inflation_hedge == "کم":
        shift = min(5, targets["طلا"])
        targets["طلا"] -= shift
        targets["درآمد ثابت"] += shift

    if horizon == "کمتر از ۶ ماه":
        original = targets["سهامی"] + targets["طلا"] + targets["نقره"] + targets["سایر کالایی"]
        shift = min(10, original)
        if original:
            factor = (original - shift) / original
            for kind in ["سهامی", "طلا", "نقره", "سایر کالایی"]:
                targets[kind] *= factor
            targets["درآمد ثابت"] += shift
    if liquidity == "روزانه":
        shift = min(5, targets["سهامی"])
        targets["سهامی"] -= shift
        targets["درآمد ثابت"] += shift
    total = sum(targets.values())
    return {key: value * 100 / total for key, value in targets.items()}


def make_portfolio(scored, targets):
    picks = []
    available = set(scored.loc[scored["پوشش داده ٪"] >= 50, "نوع دارایی"])
    active_targets = {k: v for k, v in targets.items() if k in available and v > 0}
    if not active_targets:
        return pd.DataFrame(), list(targets)
    total_target = sum(active_targets.values())
    active_targets = {k: v * 100 / total_target for k, v in active_targets.items()}

    for kind, weight in active_targets.items():
        group = scored[(scored["نوع دارایی"] == kind) & (scored["پوشش داده ٪"] >= 50)]
        group = group.sort_values("امتیاز", ascending=False).head(2)
        if group.empty:
            continue
        each = weight / len(group)
        for _, row in group.iterrows():
            picks.append({
                "id": int(row["id"]), "symbol": row["symbol"], "name": row["name"],
                "category_name": row["category_name"], "نوع دارایی": kind,
                "امتیاز": row["امتیاز"], "پوشش داده ٪": row["پوشش داده ٪"],
                "سهم پیشنهادی ٪": each,
            })
    result = pd.DataFrame(picks)
    missing = [k for k in targets if k not in available and targets[k] > 0]
    return result, missing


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
    fig.update_layout(template="plotly_white", height=390, margin=dict(l=20, r=20, t=55, b=30))
    st.plotly_chart(fig, use_container_width=True)


st.set_page_config(page_title="ایران‌فاندز", page_icon="📊", layout="wide")
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Vazirmatn:wght@400;500;600;700;800&display=swap');

/* راست‌چین‌سازی سراسری صفحه و اجزای استریملیت */
html, body, [class*="css"], [data-testid="stAppViewContainer"],
[data-testid="stMain"], [data-testid="stMainBlockContainer"],
[data-testid="stWidgetLabel"], input, textarea, button {
    font-family: "Vazirmatn", sans-serif !important;
}
html, body, [data-testid="stAppViewContainer"], [data-testid="stMain"],
[data-testid="stMainBlockContainer"], [data-testid="stVerticalBlock"],
[data-testid="stHorizontalBlock"], [data-testid="stWidgetLabel"],
[data-testid="stMarkdown"], [data-testid="stText"], label,
.stSelectbox, .stRadio, .stNumberInput, .stTextInput {
    direction: rtl !important;
    text-align: right !important;
}
[data-testid="stSidebar"] {display:none !important;}
.block-container {max-width:1450px !important; padding:2rem 2.2rem 3rem !important;}
[data-testid="stAppViewContainer"] {
    background:linear-gradient(145deg,#f5f8fc 0%,#edf3f8 55%,#f8fafc 100%);
}
[data-testid="stHeader"] {background:transparent;}
h1,h2,h3,h4,p,li {text-align:right; direction:rtl;}
h1 {color:#142b4a !important; font-weight:800 !important;}
h2,h3 {color:#1d3d60 !important; font-weight:700 !important;}
p, label, [data-testid="stCaptionContainer"] {color:#34445a;}
.hero {
    padding:30px 34px; border-radius:22px; color:white; text-align:right;
    background:linear-gradient(120deg,#102746 0%,#1d4b70 58%,#26728a 100%);
    margin:0 0 24px; box-shadow:0 12px 32px rgba(20,48,78,.16);
}
.hero h1 {color:white !important; font-size:32px; font-weight:800; margin:0 0 8px;}
.hero p {color:#e1edf7; margin:0; font-size:15px;}
div[data-testid="stVerticalBlockBorderWrapper"] {
    border:1px solid #d9e4ef !important; border-radius:18px !important;
    padding:15px 18px !important; background:rgba(255,255,255,.92) !important;
    margin:12px 0 !important; box-shadow:0 5px 18px rgba(25,55,85,.045);
}
div[role="radiogroup"] {
    direction:rtl !important; display:flex; flex-wrap:wrap; gap:9px !important;
}
div[role="radiogroup"] label {
    direction:rtl !important; text-align:right !important;
    border:1px solid #d6e1ec !important; border-radius:13px !important;
    padding:9px 14px !important; background:#f8fafc !important;
    margin:2px !important; min-height:42px; transition:all .15s ease;
}
div[role="radiogroup"] label:has(input:checked) {
    border:1.5px solid #24718a !important; background:#e8f4f7 !important;
    color:#123d55 !important; box-shadow:0 2px 8px rgba(36,113,138,.10);
}
[data-testid="stSelectbox"] > label, [data-testid="stRadio"] > label,
[data-testid="stNumberInput"] > label {font-weight:700; color:#1d3d60;}
[data-baseweb="select"] > div {
    direction:rtl !important; text-align:right !important;
    border-radius:12px !important; border-color:#cbd8e5 !important;
    background:#fff !important;
}
[data-baseweb="popover"], [role="listbox"], [role="option"] {
    direction:rtl !important; text-align:right !important;
}
/* فهرست‌های کشویی فقط برای انتخاب هستند و کادر تایپ نمایش داده نمی‌شود. */
[data-baseweb="select"] input {
    caret-color: transparent !important;
    color: transparent !important;
    text-shadow: none !important;
}
[data-testid="stMetric"] {
    direction:rtl; text-align:right; background:#fff;
    border:1px solid #dce6ef; border-radius:15px;
    padding:14px 16px; box-shadow:0 4px 14px rgba(20,48,78,.04);
}
[data-testid="stMetricLabel"], [data-testid="stMetricValue"] {text-align:right !important;}
[data-testid="stPlotlyChart"], .js-plotly-plot, .plot-container {direction:ltr !important;}
[data-testid="stAlert"] {direction:rtl; text-align:right; border-radius:13px;}
.stButton button {
    direction:rtl; border-radius:12px; font-family:"Vazirmatn",sans-serif;
}
hr {border-color:#dce5ee !important;}
</style>
<div class="hero"><h1>ایران‌فاندز</h1>
<p>سامانه هوشمند تحلیل، مقایسه و انتخاب صندوق‌های سرمایه‌گذاری ایران</p></div>
""", unsafe_allow_html=True)

funds = load_funds()
if funds.empty:
    st.error("دیتابیس صندوق‌ها پیدا نشد یا اطلاعاتی در آن وجود ندارد.")
    st.stop()

history = load_history()
menu = st.markdown("""
<style>
html, body, [class*="css"], [data-testid="stWidgetLabel"], input, textarea, button {
    font-family: "Vazirmatn", sans-serif !important;
    direction: rtl !important; text-align: right;
}
[data-testid="stAppViewContainer"], [data-testid="stMain"],
[data-testid="stMainBlockContainer"] {direction:rtl !important;}
[data-testid="stSidebar"] {display:none;}
.block-container {max-width:1500px !important;}
div[role="radiogroup"] {direction:rtl; gap:12px;}
.js-plotly-plot, .plot-container {direction:ltr;}
</style>
""", unsafe_allow_html=True)
menu = st.radio("بخش موردنظر", [
    "معرفی سبد سرمایه‌گذاری", "مقایسه صندوق‌ها", "مشاهده تک‌صندوق"
], horizontal=True, label_visibility="collapsed")
st.caption(f"📊 {len(funds):,} صندوق در پایگاه داده")

if menu == "معرفی سبد سرمایه‌گذاری":
    st.title("ساخت سبد پیشنهادی هوشمند")
    st.write("به شش سناریوی واقعی پاسخ بده. پاسخ درست یا غلطی وجود ندارد، مهم این است که رفتار و نیاز مالی خودت را صادقانه انتخاب کنی.")
    with st.container(border=True):
        st.markdown("### 🧭 ۱. چه زمانی ممکن است به این سرمایه نیاز پیدا کنی؟")
        st.caption("پولی که برای پیش‌پرداخت خانه، شهریه، درمان یا هزینه‌های ضروری لازم داری، نباید مثل پس‌انداز بلندمدت سرمایه‌گذاری شود.")
        q1 = st.radio("افق زمانی", ["کمتر از ۶ ماه", "۶ تا ۱۲ ماه", "۱ تا ۳ سال", "بیش از ۳ سال"], horizontal=True, key="q1", label_visibility="collapsed")
    with st.container(border=True):
        st.markdown("### 🎯 ۲. اگر قرار باشد فقط یک اولویت را انتخاب کنی، کدام به تو نزدیک‌تر است؟")
        st.caption("این انتخاب نشان می‌دهد در تعارض میان آرامش، حفظ قدرت خرید و رشد سرمایه، کدام برایت مهم‌تر است.")
        q2 = st.radio("اولویت اصلی", ["اصل پولم کمتر در معرض نوسان باشد", "قدرت خریدم تا حد ممکن حفظ شود", "رشد مناسب با ریسک قابل‌کنترل می‌خواهم", "برای بیشترین رشد بلندمدت، نوسان را می‌پذیرم"], horizontal=False, key="q2", label_visibility="collapsed")
    with st.container(border=True):
        st.markdown("### 🌊 ۳. تصور کن ۱۰۰ میلیون تومان سرمایه‌ات در چند هفته به ۸۵ میلیون رسیده؛ چه واکنشی داری؟")
        st.caption("به واکنش واقعی خودت فکر کن، نه تصمیمی که در شرایط آرام و بدون فشار می‌گیری.")
        q3 = st.radio("واکنش به افت ۱۵ درصدی", ["احتمالاً می‌فروشم تا بیشتر ضرر نکنم", "بخشی را نقد می‌کنم تا خیالم راحت‌تر شود", "فعلاً نگه می‌دارم و علت افت را بررسی می‌کنم", "اگر دلیل بنیادی عوض نشده باشد، حتی ممکن است اضافه کنم"], horizontal=False, key="q3", label_visibility="collapsed")
    with st.container(border=True):
        st.markdown("### 💧 ۴. از این پول، چه مقدار ممکن است در یک سال آینده لازم شود؟")
        st.caption("هزینه‌های پیش‌بینی‌نشده، اجاره، درمان، قسط و مخارج خانواده را هم در نظر بگیر.")
        q4 = st.radio("نیاز احتمالی به نقدینگی", ["بیشترِ پول را ممکن است لازم داشته باشم", "حدود نصف سرمایه را", "کمتر از یک‌چهارم سرمایه را", "به احتمال زیاد تا یک سال به آن نیاز ندارم"], horizontal=False, key="q4", label_visibility="collapsed")
    with st.container(border=True):
        st.markdown("### 🛡️ ۵. وقتی قیمت‌ها و هزینه‌های زندگی سریع بالا می‌روند، ترجیح می‌دهی چه کار کنی؟")
        st.caption("در ایران فقط کم‌نوسان بودن کافی نیست؛ حفظ قدرت خرید هم مهم است، اما پوشش تورم می‌تواند با افت‌وخیز همراه باشد.")
        q5 = st.radio("رویکرد در برابر تورم", ["آرامش و دسترسی سریع به پول برایم مهم‌تر است", "بخشی را کم‌ریسک نگه می‌دارم و بخشی را پوشش تورمی می‌دهم", "سهم قابل‌توجهی را به دارایی‌های ضدتورمی اختصاص می‌دهم", "برای حفظ قدرت خرید، نوسان زیاد طلا و سهام را هم می‌پذیرم"], horizontal=False, key="q5", label_visibility="collapsed")
    with st.container(border=True):
        st.markdown("### 🧠 ۶. تجربه‌ات از سرمایه‌گذاری در بازارهای مالی چقدر است؟")
        st.caption("تجربه به‌تنهایی به معنی ریسک‌پذیری نیست؛ این سؤال کمک می‌کند میزان پیچیدگی مناسب پیشنهاد را بسنجیم.")
        q6 = st.radio("تجربه سرمایه‌گذاری", ["تجربه جدی ندارم و بیشتر پس‌انداز نقدی داشته‌ام", "بیشتر طلا، ارز یا سپرده بانکی داشته‌ام", "صندوق‌ها یا بورس را تجربه کرده‌ام", "چند دوره صعود و افت بازار را تجربه کرده‌ام و سبد متنوع داشته‌ام"], horizontal=False, key="q6", label_visibility="collapsed")
        def format_amount():
            raw = "".join(ch for ch in st.session_state.amount_input if ch.isdigit())
            st.session_state.amount_input = f"{int(raw):,}".replace(",", "٬") if raw else ""
        if "amount_input" not in st.session_state:
            st.session_state.amount_input = ""
        st.text_input("مبلغ سرمایه‌گذاری به تومان", key="amount_input",
                      placeholder="مثلاً ۵۰٬۰۰۰٬۰۰۰", on_change=format_amount,
                      help="مبلغ را به تومان وارد کن. جداکننده سه‌رقمی خودکار است.")
        amount = int("".join(ch for ch in st.session_state.amount_input if ch.isdigit()) or "0")
        submitted = st.button("تحلیل پاسخ‌ها و معرفی سبد", type="primary")

    if submitted:
        # امتیاز ریسک بر اساس افق، هدف و واکنش واقعی به زیان محاسبه می‌شود.
        points = (
            {"کمتر از ۶ ماه": 0, "۶ تا ۱۲ ماه": 1, "۱ تا ۳ سال": 2, "بیش از ۳ سال": 3}[q1]
            + {"اصل پولم کمتر در معرض نوسان باشد": 0, "قدرت خریدم تا حد ممکن حفظ شود": 1,
               "رشد مناسب با ریسک قابل‌کنترل می‌خواهم": 2,
               "برای بیشترین رشد بلندمدت، نوسان را می‌پذیرم": 3}[q2]
            + {"احتمالاً می‌فروشم تا بیشتر ضرر نکنم": 0, "بخشی را نقد می‌کنم تا خیالم راحت‌تر شود": 1,
               "فعلاً نگه می‌دارم و علت افت را بررسی می‌کنم": 2,
               "اگر دلیل بنیادی عوض نشده باشد، حتی ممکن است اضافه کنم": 3}[q3]
            + {"بیشترِ پول را ممکن است لازم داشته باشم": 0, "حدود نصف سرمایه را": 1,
               "کمتر از یک‌چهارم سرمایه را": 2,
               "به احتمال زیاد تا یک سال به آن نیاز ندارم": 3}[q4]
        )
        risk_level = "محافظه‌کار" if points <= 3 else "متوسط" if points <= 6 else "رشدگرا" if points <= 9 else "ریسک‌پذیر"
        if q1 == "کمتر از ۶ ماه" or q4 == "بیشترِ پول را ممکن است لازم داشته باشم":
            risk_level = "محافظه‌کار"
        if q3 == "احتمالاً می‌فروشم تا بیشتر ضرر نکنم":
            risk_level = "محافظه‌کار"
        if (q1 == "بیش از ۳ سال" and q3 == "اگر دلیل بنیادی عوض نشده باشد، حتی ممکن است اضافه کنم"
                and q4 == "به احتمال زیاد تا یک سال به آن نیاز ندارم"):
            risk_level = "ریسک‌پذیر"

        inflation_hedge = (
            "کم" if q5 == "آرامش و دسترسی سریع به پول برایم مهم‌تر است"
            else "زیاد" if q5 in [
                "سهم قابل‌توجهی را به دارایی‌های ضدتورمی اختصاص می‌دهم",
                "برای حفظ قدرت خرید، نوسان زیاد طلا و سهام را هم می‌پذیرم"
            ] else "متوسط"
        )
        liquidity = "روزانه" if q4 == "بیشترِ پول را ممکن است لازم داشته باشم" else "بلندمدت"
        targets = portfolio_targets(risk_level, inflation_hedge, q1, liquidity)
        scored = score_funds(funds, history, risk_level)
        portfolio, missing = make_portfolio(scored, targets)

        st.divider()
        st.subheader(f"نتیجه تحلیل: سطح ریسک {risk_level}")
        st.caption("ترکیب پیشنهادی، تورم ساختاری اقتصاد ایران را با تخصیص بخشی از سبد به طلا و سهام لحاظ می‌کند. وزن‌ها بر اساس پاسخ‌ها تعدیل شده‌اند و پیش‌بینی قطعی تورم نیستند.")
        if portfolio.empty:
            st.warning("داده کافی برای ساخت سبد متنوع وجود ندارد. پوشش اطلاعات صندوق‌ها باید کامل‌تر شود.")
        else:
            st.metric("تعداد صندوق‌های پیشنهادی", len(portfolio))
            st.plotly_chart(px.bar(portfolio, x="symbol", y="امتیاز", color="نوع دارایی",
                                   text_auto=".1f", title="امتیاز صندوق‌های منتخب از ۱۰۰"),
                            use_container_width=True)
            st.plotly_chart(px.pie(portfolio, names="symbol", values="سهم پیشنهادی ٪",
                                   hole=0.58, title="وزن هر صندوق در سبد پیشنهادی"),
                            use_container_width=True)
            st.subheader("ترکیب هدف سبد")
            target_df = pd.DataFrame({"نوع دارایی": list(targets), "وزن هدف ٪": list(targets.values())})
            st.plotly_chart(px.pie(target_df, names="نوع دارایی", values="وزن هدف ٪",
                                   hole=0.58, title="توزیع دارایی‌ها در سبد پیشنهادی"),
                            use_container_width=True)
            st.subheader("بررسی امتیاز معیارهای هر صندوق")
            chosen = st.selectbox("صندوق مورد بررسی", portfolio["id"].tolist(),
                                  format_func=lambda x: portfolio.loc[portfolio["id"] == x, "name"].iloc[0])
            row = scored[scored["id"] == chosen].iloc[0]
            # تبدیل معیارهای ناهم‌واحد به امتیاز نسبی صفر تا صد
            parts = []
            criteria = [
                ("بازدهی", "return_year", True),
                ("آلفا", "alpha_pct", True),
                ("نوسان", "نوسان تاریخی", False),
                ("افت تاریخی", "بیشترین افت ٪", True),
                ("بتا", "beta", True),
                ("اندازه دارایی", "reported_aum", True),
                ("حباب", "price_bubble_pct", False),
                ("تمرکز پنج دارایی اول", "top5_pct", False),
            ]
            for label, column, higher in criteria:
                if column not in scored.columns:
                    continue
                values = pd.to_numeric(scored[column], errors="coerce")
                if values.notna().sum() < 2 or pd.isna(row.get(column)):
                    continue
                if column == "beta":
                    target = {"محافظه‌کار": .5, "متوسط": .8, "رشدگرا": 1.0, "ریسک‌پذیر": 1.2}[risk_level]
                    values = (100 - (values - target).abs() * 50).clip(0, 100)
                    higher = True
                ranks = values.rank(pct=True) * 100 if higher else values.rank(ascending=False, pct=True) * 100
                selected_index = scored.index[scored["id"] == chosen][0]
                parts.append({"معیار": label, "امتیاز معیار از ۱۰۰": float(ranks.loc[selected_index])})
            criteria_df = pd.DataFrame(parts).sort_values("امتیاز معیار از ۱۰۰", ascending=True)
            if criteria_df.empty:
                st.warning("برای محاسبه امتیاز معیارها، داده مقایسه‌ای کافی وجود ندارد.")
            else:
                fig = px.bar(criteria_df, x="امتیاز معیار از ۱۰۰", y="معیار",
                             orientation="h", text_auto=".1f",
                             title=f"امتیاز نرمال‌شده معیارهای {row['name']}")
                fig.update_layout(xaxis_range=[0, 100], yaxis={"categoryorder": "total ascending"})
                st.plotly_chart(fig, use_container_width=True)
            if missing:
                st.warning("برای این گروه‌ها صندوق واجد شرایط با داده کافی پیدا نشد: " + "، ".join(missing))
            if amount > 0:
                portfolio["مبلغ پیشنهادی (تومان)"] = portfolio["سهم پیشنهادی ٪"] * amount / 100
            # ثبت پیشنهاد در پایگاه داده
            try:
                with sqlite3.connect(DB_PATH) as db:
                    db.execute("PRAGMA foreign_keys=ON")
                    profile_id = db.execute(
                        "INSERT INTO investor_profiles (risk_level, investment_amount) VALUES (?, ?)",
                        (RISK_KEYS[risk_level], amount * 10 or None)).lastrowid
                    rec_id = db.execute("INSERT INTO recommendations (profile_id) VALUES (?)",
                                        (profile_id,)).lastrowid
                    for rank, (_, item) in enumerate(portfolio.iterrows(), 1):
                        db.execute("""INSERT INTO recommendation_items
                            (recommendation_id, fund_id, rank, score, allocation_pct, reason)
                            VALUES (?, ?, ?, ?, ?, ?)""",
                            (rec_id, int(item["id"]), rank, float(item["امتیاز"]),
                             float(item["سهم پیشنهادی ٪"]), "رتبه‌بندی چندمعیاره و تناسب با ترکیب ضدتورمی"))
                st.success("سبد پیشنهادی ذخیره شد.")
            except Exception as error:
                st.caption(f"ذخیره تاریخچه انجام نشد: {error}")
            st.caption("امتیازها رتبه‌بندی نسبی و آزمایشی‌اند و تضمین‌کننده بازده آینده نیستند.")

elif menu == "مقایسه صندوق‌ها":
    st.title("مقایسه جامع صندوق‌ها")
    categories = sorted(funds["category_name"].dropna().unique().tolist())
    category = st.selectbox("۱. ابتدا دسته‌بندی صندوق را انتخاب کن", categories)
    group = funds[funds["category_name"] == category].copy()
    options = {f"{r['symbol'] or 'بدون نماد'} - {r['name']}": int(r["id"])
               for _, r in group.iterrows()}
    # انتخاب صندوق‌ها با چهار فهرست ساده، بدون کادر جست‌وجوی متنی
    labels = list(options)
    selected = []
    for number in range(1, 5):
        available = ["— انتخاب صندوق —"] + [name for name in labels if name not in selected]
        choice = st.selectbox(f"انتخاب صندوق {number}", available, key=f"fund_choice_{number}")
        if choice != "— انتخاب صندوق —":
            selected.append(choice)
    if selected:
        ids = [options[x] for x in selected]
        data = funds[funds["id"].isin(ids)].copy()
        st.subheader("بازدهی در دوره‌های مختلف")
        ret = data.melt(id_vars=["symbol"], value_vars=[
            "return_1d", "return_week", "return_month", "return_quarter",
            "return_six_month", "return_year"], var_name="دوره", value_name="بازدهی")
        ret["دوره"] = ret["دوره"].map({"return_1d": "روزانه", "return_week": "هفتگی",
            "return_month": "ماهانه", "return_quarter": "سه‌ماهه",
            "return_six_month": "شش‌ماهه", "return_year": "یک‌ساله"})
        ret = sort_chart(ret, "دوره", "بازدهی")
        st.plotly_chart(px.bar(ret, x="دوره", y="بازدهی", color="symbol", barmode="group",
                               title="مقایسه بازدهی صندوق‌ها"), use_container_width=True)

        st.subheader("ریسک و عملکرد")
        risk_cols = ["alpha_pct", "beta", "sector_beta", "price_bubble_pct"]
        risk_names = {"alpha_pct": "آلفا", "beta": "بتا", "sector_beta": "بتای صنعت",
                      "price_bubble_pct": "حباب قیمتی"}
        risk = data[["symbol"] + risk_cols].melt(id_vars="symbol", var_name="معیار", value_name="مقدار")
        risk["معیار"] = risk["معیار"].map(risk_names)
        risk = sort_chart(risk, "معیار", "مقدار")
        st.plotly_chart(px.bar(risk, x="معیار", y="مقدار", color="symbol", barmode="group",
                               title="مقایسه شاخص‌های ریسک و عملکرد"), use_container_width=True)

        st.subheader("ترکیب دارایی صندوق‌ها")
        alloc = data.melt(id_vars=["symbol"], value_vars=[
            "stock_pct", "bond_pct", "deposit_pct", "cash_pct", "other_pct"],
            var_name="نوع دارایی", value_name="درصد")
        alloc["نوع دارایی"] = alloc["نوع دارایی"].map({"stock_pct": "سهام",
            "bond_pct": "اوراق", "deposit_pct": "سپرده", "cash_pct": "وجه نقد",
            "other_pct": "سایر"})
        alloc = sort_chart(alloc, "symbol", "درصد")
        st.plotly_chart(px.bar(alloc, x="symbol", y="درصد", color="نوع دارایی",
                               title="مقایسه ترکیب دارایی"), use_container_width=True)

        st.subheader("اندازه و جریان نقدینگی")
        size = data[["symbol", "reported_aum", "net_fund_flow", "individual_cash_flow"]].melt(
            id_vars="symbol", var_name="معیار", value_name="مقدار")
        size["معیار"] = size["معیار"].map({"reported_aum": "ارزش دارایی",
            "net_fund_flow": "جریان خالص صندوق", "individual_cash_flow": "جریان پول حقیقی"})
        size = sort_chart(size, "symbol", "مقدار")
        st.plotly_chart(px.bar(size, x="symbol", y="مقدار", color="معیار", barmode="group",
                               title="مقایسه اندازه و جریان نقدینگی"), use_container_width=True)

        st.subheader("امتیاز چندمعیاره")
        compare_risk = st.selectbox("سطح ریسک مبنای امتیازدهی",
                                    ["محافظه‌کار", "متوسط", "رشدگرا", "ریسک‌پذیر"],
                                    index=1, key="compare_risk")
        scored = score_funds(funds, history, compare_risk)
        scores = data[["id", "symbol"]].merge(scored[["id", "امتیاز", "پوشش داده ٪"]], on="id")
        scores = scores.sort_values("امتیاز", ascending=False)
        st.plotly_chart(px.bar(scores, x="symbol", y="امتیاز", text_auto=".1f",
                               title="امتیاز کلی هر صندوق از ۱۰۰"), use_container_width=True)

        st.subheader("گردش پرتفوی و معاملات")
        turnover = data[["symbol", "turnover_pct", "gross_turnover_pct"]].melt(
            id_vars="symbol", var_name="معیار", value_name="درصد")
        turnover["معیار"] = turnover["معیار"].map({
            "turnover_pct": "گردش پرتفوی", "gross_turnover_pct": "گردش ناخالص"})
        turnover = sort_chart(turnover, "symbol", "درصد")
        st.plotly_chart(px.bar(turnover, x="symbol", y="درصد", color="معیار",
                               barmode="group", title="مقایسه گردش پرتفوی"),
                        use_container_width=True)
        trade_data = data[["symbol", "purchases", "sales", "net_purchases"]].melt(
            id_vars="symbol", var_name="معیار", value_name="مبلغ")
        trade_data["معیار"] = trade_data["معیار"].map({
            "purchases": "خرید صندوق", "sales": "فروش صندوق",
            "net_purchases": "خالص خرید صندوق"})
        trade_data = sort_chart(trade_data, "symbol", "مبلغ")
        st.plotly_chart(px.bar(trade_data, x="symbol", y="مبلغ", color="معیار",
                               barmode="group", title="مقایسه خرید، فروش و خالص خرید صندوق‌ها"),
                        use_container_width=True)

        st.subheader("ارزش دارایی و ارزش روز صندوق")
        assets = data[["symbol", "latest_aum", "reported_aum"]].melt(
            id_vars="symbol", var_name="معیار", value_name="ارزش")
        assets["معیار"] = assets["معیار"].map({
            "latest_aum": "آخرین ارزش دارایی ثبت‌شده",
            "reported_aum": "ارزش دارایی گزارش‌شده"})
        assets = sort_chart(assets, "symbol", "ارزش")
        st.plotly_chart(px.bar(assets, x="symbol", y="ارزش", color="معیار",
                               barmode="group", title="مقایسه ارزش دارایی صندوق‌ها"),
                        use_container_width=True)

        st.subheader("جریان پول حقیقی")
        flows = data[["symbol", "individual_cash_flow", "individual_buy_value",
                      "individual_sell_value"]].melt(
            id_vars="symbol", var_name="معیار", value_name="مقدار")
        flows["معیار"] = flows["معیار"].map({
            "individual_cash_flow": "جریان خالص حقیقی",
            "individual_buy_value": "خرید حقیقی", "individual_sell_value": "فروش حقیقی"})
        flows = sort_chart(flows, "symbol", "مقدار")
        st.plotly_chart(px.bar(flows, x="symbol", y="مقدار", color="معیار",
                               barmode="group", title="مقایسه جریان پول حقیقی"),
                        use_container_width=True)

        st.subheader("ریسک تاریخی")
        hist_metrics = data[["symbol"]].copy()
        scored_all = score_funds(funds, history, compare_risk)
        hist_metrics = hist_metrics.merge(
            scored_all[["symbol", "نوسان تاریخی", "بیشترین افت ٪"]], on="symbol", how="left")
        hist_long = hist_metrics.melt(id_vars="symbol", var_name="معیار", value_name="درصد")
        hist_long = sort_chart(hist_long, "symbol", "درصد")
        st.plotly_chart(px.bar(hist_long, x="symbol", y="درصد", color="معیار",
                               barmode="group", title="مقایسه نوسان و بیشترین افت تاریخی"),
                        use_container_width=True)

        # انتخاب معیار توسط کاربر و نمایش میله‌ای صندوق‌ها کنار هم
        st.subheader("مقایسه دلخواه یک معیار")
        st.caption("مثلاً آلفا یا بازدهی شش‌ماهه را انتخاب کن تا میله هر صندوق کنار بقیه دیده شود.")
        metric_options = {
            "بازدهی روزانه (٪)": "return_1d",
            "بازدهی هفتگی (٪)": "return_week",
            "بازدهی یک‌ماهه (٪)": "return_month",
            "بازدهی سه‌ماهه (٪)": "return_quarter",
            "بازدهی شش‌ماهه (٪)": "return_six_month",
            "بازدهی یک‌ساله (٪)": "return_year",
            "آلفا (٪)": "alpha_pct",
            "بتا": "beta",
            "بتای صنعت": "sector_beta",
            "حباب قیمتی (٪)": "price_bubble_pct",
            "ارزش دارایی": "reported_aum",
            "جریان خالص صندوق": "net_fund_flow",
            "گردش پرتفوی (٪)": "turnover_pct",
            "خالص خرید صندوق": "net_purchases",
            "جریان پول حقیقی": "individual_cash_flow",
            "تمرکز پنج دارایی اول (٪)": "top5_pct",
            "تعداد دارایی‌های پرتفوی": "holding_count",
        }
        # فقط معیارهایی نمایش داده می‌شوند که برای دست‌کم یک صندوق انتخاب‌شده داده دارند.
        available_metrics = {
            label: column for label, column in metric_options.items()
            if column in data.columns and pd.to_numeric(data[column], errors="coerce").notna().any()
        }
        if not available_metrics:
            st.info("برای صندوق‌های انتخاب‌شده، داده‌ای برای مقایسه موجود نیست.")
        else:
            chosen_metric = st.selectbox(
                "۱. معیار موردنظر را انتخاب کن",
                list(available_metrics), key="compare_metric"
            )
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
                    template="plotly_white", height=420,
                    xaxis_title="صندوق", yaxis_title=chosen_metric,
                    xaxis={"categoryorder": "total descending"},
                    margin=dict(l=20, r=20, t=60, b=35)
                )
                st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("برای نمایش نمودارها، حداقل یک صندوق انتخاب کن.")

else:
    st.title("مشاهده و تحلیل تک‌صندوق")
    options = {f"{r['symbol'] or 'بدون نماد'} - {r['name']}": int(r["id"])
               for _, r in funds.iterrows()}
    selected_name = st.selectbox("صندوق موردنظر را انتخاب کن", list(options))
    fund_id = options[selected_name]
    row = funds[funds["id"] == fund_id].iloc[0]
    st.subheader(f"{row['name']} ({row['symbol'] or 'بدون نماد'})")
    cols = st.columns(4)
    cols[0].metric("دسته‌بندی", str(row["category_name"]))
    cols[1].metric("ارزش دارایی", f"{row['reported_aum']:,.0f}" if pd.notna(row["reported_aum"]) else "ناموجود")
    cols[2].metric("بازدهی یک‌ساله", f"{row['return_year']:.2f}٪" if pd.notna(row["return_year"]) else "ناموجود")
    cols[3].metric("بتا", f"{row['beta']:.2f}" if pd.notna(row["beta"]) else "ناموجود")

    profile = st.selectbox("سطح ریسک برای محاسبه امتیاز این صندوق",
                           ["محافظه‌کار", "متوسط", "رشدگرا", "ریسک‌پذیر"],
                           index=1, key="single_fund_risk")
    single_score = score_funds(funds, history, profile)
    score_row = single_score[single_score["id"] == fund_id].iloc[0]
    st.metric("امتیاز چندمعیاره", f"{score_row['امتیاز']:.1f} از ۱۰۰"
              if pd.notna(score_row["امتیاز"]) else "داده کافی نیست")
    st.caption(f"پوشش معیارهای امتیازدهی: {score_row['پوشش داده ٪']:.0f}٪")

    st.subheader("بازدهی در دوره‌های مختلف")
    returns = pd.DataFrame({"دوره": ["روزانه", "هفتگی", "ماهانه", "سه‌ماهه", "شش‌ماهه", "یک‌ساله"],
        "بازدهی ٪": [row["return_1d"], row["return_week"], row["return_month"],
        row["return_quarter"], row["return_six_month"], row["return_year"]]})
    show_bar(returns.dropna(), "دوره", "بازدهی ٪", "نمودار بازدهی صندوق")

    price_history = selected_history = history[history["asset_id"] == row["investats_id"]].copy()
    if not price_history.empty:
        price_history["close"] = pd.to_numeric(price_history["close"], errors="coerce")
        price_history = price_history.dropna(subset=["close"])
        if not price_history.empty:
            st.plotly_chart(px.line(price_history, x="return_date", y="close",
                                    title="روند قیمت ثبت‌شده صندوق"),
                            use_container_width=True)

    st.subheader("ترکیب دارایی")
    allocation = pd.DataFrame({"نوع دارایی": ["سهام", "اوراق", "سپرده", "وجه نقد", "سایر"],
        "درصد": [row["stock_pct"], row["bond_pct"], row["deposit_pct"],
                 row["cash_pct"], row["other_pct"]]}).dropna()
    if not allocation.empty:
        st.plotly_chart(px.bar(allocation, x="نوع دارایی", y="درصد",
                               title="ترکیب دارایی صندوق"), use_container_width=True)

    st.subheader("شاخص‌های ریسک و عملکرد")
    metrics = pd.DataFrame({"شاخص": ["آلفا", "بتا", "بتای صنعت", "حباب قیمتی"],
        "مقدار": [row["alpha_pct"], row["beta"], row["sector_beta"], row["price_bubble_pct"]]}).dropna()
    show_bar(metrics, "شاخص", "مقدار", "شاخص‌های ریسک و عملکرد")

    st.subheader("اطلاعات پرتفوی")
    with sqlite3.connect(f"file:{DB_PATH.resolve()}?mode=ro", uri=True) as db:
        portfolio = pd.read_sql_query("""
            SELECT holding, holding_symbol, holding_group, market_value, weight
            FROM fund_portfolio
            WHERE fund_id=? AND report_date=(SELECT MAX(report_date) FROM fund_portfolio WHERE fund_id=?)
            ORDER BY weight DESC LIMIT 10
        """, db, params=(fund_id, fund_id))
    if not portfolio.empty:
        st.plotly_chart(px.bar(portfolio, x="holding_symbol", y="weight",
                               hover_data=["holding", "holding_group", "market_value"],
                               title="۱۰ دارایی بزرگ پرتفوی صندوق"), use_container_width=True)
    else:
        st.info("اطلاعات پرتفوی این صندوق در دیتابیس موجود نیست.")

    st.subheader("مشخصات و اطلاعات تکمیلی")
    details = [
        ("مدیر", row["manager"]), ("تاریخ آغاز فعالیت", row["initiation_date"]),
        ("متولی", row["custodian"]), ("ضامن", row["guarantor"]), ("حسابرس", row["auditor"]),
        ("جریان خالص صندوق", row["net_fund_flow"]), ("جریان پول حقیقی", row["individual_cash_flow"]),
        ("گردش پرتفوی ٪", row["turnover_pct"]), ("تعداد دارایی‌های پرتفوی", row["holding_count"]),
        ("تمرکز پنج دارایی اول ٪", row["top5_pct"]),
    ]
    for label, value in details:
        if pd.notna(value):
            st.write(f"**{label}:** {value}")
    st.caption("نمودارها فقط بر اساس اطلاعات موجود در پایگاه داده نمایش داده می‌شوند. داده ناموجود به‌عنوان صفر در نظر گرفته نشده است.")

st.divider()
st.caption("منبع داده: Investats API v2 | تحلیل‌ها و امتیازها بر پایه داده‌های ذخیره‌شده در ایران‌فاندز")
