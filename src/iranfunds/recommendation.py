def portfolio_targets(risk_level, inflation_hedge=None, horizon=None, experienced=False,
                     priority=None, behavior=None, max_loss=None, experience=None):
    """وزن‌های ثابت گروه‌های دارایی را بر اساس سطح ریسک برمی‌گرداند."""
    allocations = {
        "محافظه‌کار": {"درآمد ثابت": 35, "طلا": 40, "سهامی": 15, "مختلط": 5, "شاخصی": 5},
        "متوسط": {"درآمد ثابت": 25, "طلا": 35, "سهامی": 25, "مختلط": 5, "بخشی": 5, "شاخصی": 5},
        "رشدگرا": {"درآمد ثابت": 15, "طلا": 35, "نقره": 3, "سهامی": 30, "مختلط": 5, "بخشی": 6, "شاخصی": 6},
        "ریسک‌پذیر": {"درآمد ثابت": 10, "طلا": 30, "نقره": 5, "سهامی": 25, "بخشی": 10, "شاخصی": 10, "سهامی اهرمی": 10},
    }
    return allocations[risk_level].copy()


"""منطق مستقل و قابل‌آزمون برای انتخاب صندوق و نمایش امتیاز معیارها."""

import pandas as pd


def peer_percentile(values, groups, higher=True):
    """رتبه نسبی را در گروه همتا می‌سازد؛ گروه تک‌عضوی امتیاز خنثی می‌گیرد."""
    values = pd.to_numeric(values, errors="coerce")
    grouped = values.groupby(groups)
    ranked = grouped.rank(pct=True) if higher else grouped.rank(ascending=False, pct=True)
    counts = grouped.transform("count")
    return ranked.where(counts > 1, 0.5).where(values.notna()) * 100


CRITERIA = [
    ("بازدهی چنددوره‌ای", "امتیاز بازدهی", 25),
    ("آلفا", "امتیاز آلفا", 10),
    ("تناسب بتا با ریسک", "امتیاز بتا", 10),
    ("اندازه دارایی", "امتیاز اندازه دارایی", 10),
    ("تناسب ترکیب دارایی", "امتیاز ترکیب دارایی", 10),
    ("حباب", "امتیاز حباب", 5),
    ("تنوع پرتفوی", "امتیاز تنوع", 5),
]


def fund_strategy(row):
    """استراتژی صندوق را جدا از کلاس دارایی تشخیص می‌دهد."""
    category = str(row.get("category_name") or "").strip().lower()
    name = str(row.get("name") or "").strip().lower()
    label = f"{category} {name}"
    # دسته رسمی منبع بر نام صندوق اولویت دارد، اما کلاس دارایی مقدم بر سبک است.
    blocked = [("بازنشستگی", "بازنشستگی"), ("تضمین اصل", "تضمین اصل سرمایه"), ("بازارگردانی", "بازارگردانی"), ("خصوصی", "خصوصی"), ("جسورانه", "جسورانه"), ("پروژه", "پروژه‌ای"), ("زمین و ساختمان", "املاک و مستغلات"), ("املاک", "املاک و مستغلات"), ("مستغلات", "املاک و مستغلات"), ("صندوق در صندوق", "صندوق در صندوق")]
    for word, result in blocked:
        if word in category: return result
    if "بخشی" in category: return "بخشی"
    if "سپرده کالایی" in category: return "سایر کالایی"
    if any(x in category for x in ["درآمد ثابت", "اوراق", "ثابت"]): return "درآمد ثابت"
    if "شاخصی" in category: return "شاخصی"
    if "اهرم" in category: return "اهرمـی"
    if any(x in label for x in ["بازارگردانی", "market making"]): return "بازارگردانی"
    if any(x in label for x in ["خصوصی", "private"]): return "خصوصی"
    if any(x in label for x in ["پروژه", "خورشیدی", "انرژی تجدیدپذیر"]): return "پروژه‌ای"
    if any(x in label for x in ["نقره", "silver"]): return "نقره"
    if any(x in label for x in ["طلا", "سکه", "gold"]): return "طلا"
    if "سپرده کالایی" in label: return "سایر کالایی"
    if any(x in label for x in ["درآمد ثابت", "اوراق", "ثابت"]): return "درآمد ثابت"
    if "مختلط" in label: return "مختلط"
    if any(x in label for x in ["کالایی", "کالا", "commodity", "انرژی", "نفت", "زراعی"]): return "سایر کالایی"
    if any(x in label for x in ["املاک", "مستغلات", "real estate", "زمین و ساختمان"]): return "املاک و مستغلات"
    if "جسورانه" in label or "venture" in label: return "جسورانه"
    if "صندوق در صندوق" in label or "fund of funds" in label: return "صندوق در صندوق"
    if "تضمین اصل" in label or "guaranteed principal" in label: return "تضمین اصل سرمایه"
    if any(x in label for x in ["اهرم", "leveraged"]): return "اهرمـی"
    if any(x in label for x in ["شاخصی", "index fund", "index-based"]): return "شاخصی"
    if any(x in label for x in ["بخشی", "صنعت", "پتروشیمی", "فلزات", "پالایشی", "بانکی", "دارویی", "سیمانی", "زراعت", "خودرو", "فناوری", "برق"]): return "بخشی"
    if any(x in label for x in ["سهام", "stock", "equity"]): return "سهامی متنوع"
    stock = pd.to_numeric(row.get("stock_pct"), errors="coerce")
    bond = pd.to_numeric(row.get("bond_pct"), errors="coerce")
    deposit = pd.to_numeric(row.get("deposit_pct"), errors="coerce")
    fixed = sum(value for value in [bond, deposit] if pd.notna(value))
    if (pd.notna(bond) or pd.notna(deposit)) and fixed >= 55: return "درآمد ثابت"
    if pd.notna(stock) and stock >= 50: return "سهامی متنوع"
    if pd.notna(stock) and (pd.notna(bond) or pd.notna(deposit)) and 20 <= stock < 50 and 20 <= fixed < 55:
        return "مختلط"
    return "نامشخص"


def fund_peer_group(row):
    """گروه همتای مناسب برای مقایسه عملکرد صندوق را مشخص می‌کند."""
    strategy = fund_strategy(row)
    if strategy == "بخشی":
        label = str(row.get("name") or "").lower()
        sectors = {
            "پتروشیمی": ["پتروشیمی"],
            "فلزات": ["فلزات", "فولاد", "مس"],
            "پالایشی": ["پالایشی", "پالایش"],
            "نفت و گاز": ["نفت", "نفتو"],
            "بانکی": ["بانک", "بانکی"],
            "دارویی": ["دارو", "دارویی"],
            "سیمانی": ["سیمان"],
            "زراعت": ["زراعت", "کشاورزی"],
            "خودرویی": ["خودرو", "قطعه"],
            "فناوری": ["فناوری", "تکنولوژی"],
            "برق": ["برق", "نیروگاهی"],
        }
        for sector, words in sectors.items():
            if any(word in label for word in words):
                return "سهامی بخشی " + sector
        return "سهامی بخشی سایر"
    if strategy in ["شاخصی", "اهرمـی"]:
        return "سهامی " + strategy
    if strategy == "سهامی متنوع":
        return "سهامی متنوع"
    return classify_fund(row)


def classify_fund(row):
    """کلاس دارایی صندوق را برای تعیین وزن سبد مشخص می‌کند."""
    strategy = fund_strategy(row)
    if strategy in ["خصوصی", "پروژه‌ای", "بازارگردانی", "املاک و مستغلات", "جسورانه", "صندوق در صندوق", "تضمین اصل سرمایه", "سایر کالایی", "بازنشستگی", "نامشخص"]:
        return strategy
    if strategy in ["نقره", "طلا", "درآمد ثابت", "مختلط", "سایر کالایی"]:
        return strategy
    stock = pd.to_numeric(row.get("stock_pct"), errors="coerce")
    bond = pd.to_numeric(row.get("bond_pct"), errors="coerce")
    deposit = pd.to_numeric(row.get("deposit_pct"), errors="coerce")
    fixed = sum(value for value in [bond, deposit] if pd.notna(value))
    if strategy == "مختلط": return "مختلط"
    if strategy == "شاخصی": return "شاخصی"
    if strategy == "بخشی": return "بخشی"
    if strategy == "اهرمـی": return "سهامی اهرمی"
    if strategy == "سهامی متنوع":
        if (pd.notna(bond) or pd.notna(deposit)) and fixed >= 55: return "درآمد ثابت"
        if pd.notna(stock) and 20 <= stock < 50 and 20 <= fixed < 55: return "مختلط"
        return "سهامی"
    if (pd.notna(bond) or pd.notna(deposit)) and fixed >= 55: return "درآمد ثابت"
    if pd.notna(stock) and stock >= 50: return "سهامی"
    if pd.notna(stock) and (pd.notna(bond) or pd.notna(deposit)) and 20 <= stock < 50 and 20 <= fixed < 55:
        return "مختلط"
    return "نامشخص"

def _allocate_with_cap(weights, total_weight, cap):
    """وزن یک گروه را متناسب با امتیاز پخش می‌کند و سقف هر صندوق را رعایت می‌کند."""
    weights = pd.Series(weights, dtype=float)
    result = pd.Series(0.0, index=weights.index)
    remaining = float(total_weight)
    caps = (pd.Series(float(cap), index=weights.index) if not isinstance(cap, pd.Series)
            else pd.to_numeric(cap, errors="coerce").reindex(weights.index).fillna(0))
    for _ in range(len(weights) + 1):
        if remaining <= 0.000001:
            break
        capacity = (caps - result).clip(lower=0)
        indexes = capacity[capacity > 0.000001].index
        if len(indexes) == 0:
            break
        scores = weights.loc[indexes].clip(lower=0)
        if float(scores.sum()) <= 0:
            scores = pd.Series(1.0, index=indexes)
        additions = remaining * scores / float(scores.sum())
        additions = pd.concat([additions, capacity.loc[indexes]], axis=1).min(axis=1)
        result.loc[indexes] += additions
        remaining = max(0.0, float(total_weight) - float(result.sum()))
    return result


def make_portfolio(scored, targets, min_coverage=35, min_score=50, min_weight=0.01,
                   exclude_sector=False, conservative=False, redistribute_missing=True,
                   risk_level="متوسط", experienced=False, horizon=None):
    """سبد را با تفکیک کلاس دارایی و استراتژی صندوق می‌سازد."""
    eligible = scored[
        (pd.to_numeric(scored["پوشش داده ٪"], errors="coerce") >= min_coverage)
        & (pd.to_numeric(scored["امتیاز"], errors="coerce") >= min_score)
    ].copy()
    eligible["امتیاز"] = pd.to_numeric(eligible["امتیاز"], errors="coerce")
    eligible["پوشش داده ٪"] = pd.to_numeric(eligible["پوشش داده ٪"], errors="coerce")
    if "سبک صندوق" not in eligible:
        eligible["سبک صندوق"] = eligible.apply(fund_strategy, axis=1)
    excluded = ["نامشخص", "خصوصی", "پروژه‌ای", "بازارگردانی", "املاک و مستغلات", "جسورانه", "صندوق در صندوق", "تضمین اصل سرمایه", "سایر کالایی", "بازنشستگی"]
    blocked_styles = ["خصوصی", "پروژه‌ای", "بازارگردانی", "املاک و مستغلات", "جسورانه", "صندوق در صندوق", "تضمین اصل سرمایه", "سایر کالایی", "بازنشستگی"]
    eligible = eligible[~eligible["سبک صندوق"].isin(blocked_styles)].copy()
    eligible = eligible[~eligible["نوع دارایی"].isin(excluded)].copy()
    if exclude_sector or conservative:
        eligible = eligible[eligible["سبک صندوق"] != "بخشی"].copy()
    leverage_ok = (risk_level == "ریسک‌پذیر" and experienced
                   and horizon in ["۱ تا ۳ سال", "بیش از ۳ سال"])
    if not leverage_ok:
        eligible = eligible[eligible["سبک صندوق"] != "اهرمـی"].copy()
    if eligible.empty:
        return pd.DataFrame(), list(targets)

    def group_candidates(kind):
        group = eligible[eligible["نوع دارایی"] == kind].sort_values(
            ["امتیاز", "پوشش داده ٪"], ascending=[False, False]).copy()
        selected, caps = [], []
        used_sector = used_leverage = False
        for index, row in group.iterrows():
            strategy = row["سبک صندوق"]
            if strategy == "بخشی":
                if used_sector: continue
                used_sector = True
                cap_value = 15.0
            elif strategy == "اهرمـی":
                if used_leverage: continue
                used_leverage = True
                cap_value = 10.0
            else:
                cap_value = 40.0
            selected.append(index)
            caps.append(cap_value)
        return group.loc[selected].assign(_سقف=caps)

    candidates = {kind: group_candidates(kind) for kind in targets}
    active = {kind: float(weight) for kind, weight in targets.items()
              if float(weight) >= min_weight and not candidates.get(kind, pd.DataFrame()).empty}
    missing = [kind for kind, weight in targets.items()
               if float(weight) >= min_weight and kind not in active]
    if not active:
        return pd.DataFrame(), list(dict.fromkeys(missing))

    while active:
        capacities = pd.Series({kind: min(100.0, float(candidates[kind]["_سقف"].sum())) for kind in active})
        if float(capacities.sum()) < 99.999:
            removed = min(active, key=active.get)
            active.pop(removed)
            missing.append(removed)
            continue
        allocations = _allocate_with_cap(pd.Series(active), 100.0, capacities)
        chosen = {}
        for kind, weight in allocations.items():
            if weight <= 0: continue
            group = candidates[kind].copy()
            group["_ظرفیت تجمعی"] = group["_سقف"].cumsum()
            group = group[group["_ظرفیت تجمعی"].shift(fill_value=0) < weight]
            chosen[kind] = group
        active = allocations.to_dict()
        break
    if not active:
        return pd.DataFrame(), list(dict.fromkeys(missing))

    picks = []
    for kind, group_weight in active.items():
        group = chosen[kind]
        fund_weights = _allocate_with_cap(
            group["امتیاز"].clip(lower=0).set_axis(group["id"].astype(int)),
            total_weight=group_weight,
            cap=group["_سقف"].set_axis(group["id"].astype(int)),
        )
        for _, fund in group.iterrows():
            fund_id = int(fund["id"])
            weight = float(fund_weights.loc[fund_id])
            if weight > 0:
                picks.append({
                    "id": fund_id, "symbol": fund.get("symbol"), "name": fund["name"],
                    "category_name": fund.get("category_name"), "نوع دارایی": kind,
                    "سبک صندوق": fund["سبک صندوق"], "امتیاز": float(fund["امتیاز"]),
                    "پوشش داده ٪": float(fund["پوشش داده ٪"]), "سهم پیشنهادی ٪": weight,
                })
    result = pd.DataFrame(picks)
    if result.empty:
        return result, list(dict.fromkeys(missing))
    difference = 100.0 - float(result["سهم پیشنهادی ٪"].sum())
    if abs(difference) > 0.000001:
        index = result["سهم پیشنهادی ٪"].idxmax()
        result.loc[index, "سهم پیشنهادی ٪"] += difference
    return result.sort_values("سهم پیشنهادی ٪", ascending=False).reset_index(drop=True), list(dict.fromkeys(missing))



def fund_alternatives(scored, portfolio, targets, risk_level="متوسط",
                      experienced=False, horizon=None, top_n=3,
                      min_coverage=35, min_score=50):
    """چند صندوق واجد شرایط بعدی هر گروه را برای مقایسه نشان می‌دهد."""
    data = scored.copy()
    if data.empty:
        return pd.DataFrame()
    if "سبک صندوق" not in data:
        data["سبک صندوق"] = data.apply(fund_strategy, axis=1)

    coverage = pd.to_numeric(data["پوشش داده ٪"], errors="coerce")
    score = pd.to_numeric(data["امتیاز"], errors="coerce")
    blocked = [
        "نامشخص", "خصوصی", "پروژه‌ای", "بازارگردانی", "املاک و مستغلات",
        "جسورانه", "صندوق در صندوق", "تضمین اصل سرمایه", "سایر کالایی", "بازنشستگی",
    ]
    blocked_styles = [x for x in blocked if x != "نامشخص"]
    data = data[
        (coverage >= min_coverage) & (score >= min_score)
        & ~data["نوع دارایی"].isin(blocked)
        & ~data["سبک صندوق"].isin(blocked_styles)
        & data["نوع دارایی"].isin(targets)
    ].copy()

    leverage_ok = (risk_level == "ریسک‌پذیر" and experienced
                   and horizon in ["۱ تا ۳ سال", "بیش از ۳ سال"])
    if not leverage_ok:
        data = data[data["سبک صندوق"] != "اهرمـی"].copy()
    if risk_level == "محافظه‌کار":
        data = data[data["سبک صندوق"] != "بخشی"].copy()

    selected_ids = set()
    selected_scores = {}
    if not portfolio.empty:
        selected_ids = set(pd.to_numeric(portfolio["id"], errors="coerce").dropna().astype(int))
        selected_scores = portfolio.groupby("نوع دارایی")["امتیاز"].min().to_dict()
    data = data[~pd.to_numeric(data["id"], errors="coerce").isin(selected_ids)].copy()

    rows = []
    for kind in targets:
        group = data[data["نوع دارایی"] == kind].sort_values(
            ["امتیاز", "پوشش داده ٪"], ascending=[False, False]
        ).head(top_n).copy()
        if group.empty:
            continue
        baseline = selected_scores.get(kind)
        group["امتیاز منتخب مبنا"] = baseline
        group["اختلاف با منتخب"] = (
            pd.to_numeric(group["امتیاز"], errors="coerce") - baseline
            if baseline is not None else float("nan")
        )
        group["رتبه جایگزین"] = range(1, len(group) + 1)
        rows.append(group[[
            "نوع دارایی", "symbol", "name", "سبک صندوق", "امتیاز",
            "پوشش داده ٪", "امتیاز منتخب مبنا", "اختلاف با منتخب", "رتبه جایگزین",
        ]])
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def portfolio_overlap(holdings, portfolio):
    """هم‌پوشانی نمادهای پرتفوی را با وزن هر صندوق در سبد محاسبه می‌کند."""
    empty = pd.DataFrame()
    if portfolio.empty:
        return empty, empty, empty

    selected = portfolio[["id", "symbol", "name", "سهم پیشنهادی ٪"]].copy()
    if holdings.empty:
        coverage = selected.rename(columns={
            "id": "fund_id", "symbol": "نماد صندوق", "name": "نام صندوق",
            "سهم پیشنهادی ٪": "وزن در سبد ٪",
        })
        coverage["تاریخ گزارش"] = None
        coverage["تعداد دارایی"] = 0
        coverage["مجموع وزن گزارش‌شده ٪"] = 0.0
        return empty, empty, coverage

    data = holdings.copy()
    data["weight"] = pd.to_numeric(data["weight"], errors="coerce")
    data = data[data["weight"] > 0].copy()
    data["_holding_id"] = data["holding_investats_id"].fillna("").astype(str).str.strip()
    data.loc[data["_holding_id"] == "", "_holding_id"] = (
        "symbol:" + data["holding_symbol"].fillna("").astype(str).str.strip().str.upper()
    )
    missing_key = data["_holding_id"].isin(["", "symbol:"])
    data.loc[missing_key, "_holding_id"] = (
        "name:" + data.loc[missing_key, "holding"].fillna("").astype(str).str.strip().str.lower()
    )
    data = data[~data["_holding_id"].isin(["name:", ""])].copy()

    # بعضی پاسخ‌ها وزن را به شکل اعشاری و بعضی به شکل درصد ذخیره می‌کنند.
    for fund_id, indexes in data.groupby("fund_id").groups.items():
        total = float(data.loc[indexes, "weight"].sum())
        if 0 < total <= 1.5:
            data.loc[indexes, "weight"] *= 100

    data = data.groupby(
        ["fund_id", "_holding_id"], as_index=False
    ).agg({
        "weight": "sum", "holding": "first", "holding_symbol": "first",
        "report_date": "max",
    })
    coverage_rows = []
    for _, fund in selected.iterrows():
        rows = data[data["fund_id"] == fund["id"]]
        coverage_rows.append({
            "fund_id": int(fund["id"]),
            "نماد صندوق": fund["symbol"],
            "نام صندوق": fund["name"],
            "وزن در سبد ٪": float(fund["سهم پیشنهادی ٪"]),
            "تاریخ گزارش": rows["report_date"].max() if not rows.empty else None,
            "تعداد دارایی": int(len(rows)),
            "مجموع وزن گزارش‌شده ٪": float(rows["weight"].sum()) if not rows.empty else 0.0,
        })
    coverage = pd.DataFrame(coverage_rows)

    exposures = data.merge(
        selected[["id", "سهم پیشنهادی ٪"]], left_on="fund_id", right_on="id", how="inner"
    )
    exposures["سهم از کل سبد ٪"] = (
        exposures["weight"] * exposures["سهم پیشنهادی ٪"] / 100
    )
    exposures["نام دارایی"] = exposures["holding_symbol"].fillna("").astype(str).str.strip()
    blank_symbol = exposures["نام دارایی"] == ""
    exposures.loc[blank_symbol, "نام دارایی"] = exposures.loc[blank_symbol, "holding"].fillna("نامشخص")
    exposures = exposures.groupby("_holding_id", as_index=False).agg({
        "نام دارایی": "first", "سهم از کل سبد ٪": "sum", "fund_id": "nunique",
    }).rename(columns={"fund_id": "تعداد صندوق‌های دارای این دارایی"})
    exposures = exposures.sort_values("سهم از کل سبد ٪", ascending=False).reset_index(drop=True)

    pair_rows = []
    fund_ids = selected["id"].tolist()
    for i, first_id in enumerate(fund_ids):
        first = data[data["fund_id"] == first_id].set_index("_holding_id")
        if first.empty:
            continue
        for second_id in fund_ids[i + 1:]:
            second = data[data["fund_id"] == second_id].set_index("_holding_id")
            common = first.index.intersection(second.index)
            if len(common) == 0:
                shared = 0.0
                common_names = ""
            else:
                shared = float(pd.concat([
                    first.loc[common, "weight"].rename("a"),
                    second.loc[common, "weight"].rename("b"),
                ], axis=1).min(axis=1).sum())
                common_names = "، ".join(
                    str(x) for x in first.loc[common, "holding_symbol"].fillna(
                        first.loc[common, "holding"]
                    ).tolist()[:8]
                )
            a = selected[selected["id"] == first_id].iloc[0]
            b = selected[selected["id"] == second_id].iloc[0]
            pair_rows.append({
                "صندوق اول": a["symbol"] or a["name"],
                "صندوق دوم": b["symbol"] or b["name"],
                "وزن مشترک در دو پرتفوی ٪": shared,
                "تعداد دارایی مشترک": int(len(common)),
                "نمادهای مشترک": common_names,
            })
    pairs = pd.DataFrame(pair_rows)
    if not pairs.empty:
        pairs = pairs.sort_values(
            "وزن مشترک در دو پرتفوی ٪", ascending=False
        ).reset_index(drop=True)
    return pairs, exposures, coverage

def score_breakdown(scored, fund_id):
    """امتیاز معیارها، داده خام ورودی و سهم وزنی را از خروجی مدل می‌سازد."""
    selected = scored[scored["id"] == fund_id]
    if selected.empty:
        return pd.DataFrame()

    row = selected.iloc[0]
    coverage = pd.to_numeric(row.get("پوشش داده ٪"), errors="coerce")
    total_weight = pd.to_numeric(row.get("مجموع وزن مؤثر", coverage * 0.75), errors="coerce")
    if pd.isna(coverage) or coverage <= 0 or pd.isna(total_weight) or total_weight <= 0:
        return pd.DataFrame()

    def number(column):
        value = pd.to_numeric(row.get(column), errors="coerce")
        return f"{value:.3f}" if pd.notna(value) else "ناموجود"

    beta_targets = {"محافظه‌کار": 0.5, "متوسط": 0.8, "رشدگرا": 1.0, "ریسک‌پذیر": 1.2}
    inputs = {
        "بازدهی چنددوره‌ای": (
            f"۱ساله: {number('return_year')}٪، ۶ماهه: {number('return_six_month')}٪، "
            f"۳ماهه: {number('return_quarter')}٪، ماهانه: {number('return_month')}٪ "
            "(رتبه همتا با وزن‌های ۳۵، ۳۰، ۲۰ و ۱۵)"
        ),
        "آلفا": f"آلفای ثبت‌شده: {number('alpha_pct')}٪ (رتبه در گروه همتا)",
        "تناسب بتا با ریسک": (
            f"بتای صندوق: {number('beta')}، بتای هدف سطح ریسک: "
            f"{beta_targets.get(row.get('سطح ریسک'), 'طبق سطح انتخابی')} "
            "(ابتدا فاصله از بتای هدف به امتیاز تبدیل و سپس با گروه همتا سنجیده می‌شود)"
        ),
        "اندازه دارایی": (
            f"دارایی گزارش‌شده: {number('reported_aum')} ریال، "
            f"دارایی جاری: {number('latest_aum')} ریال (رتبه لگاریتم دارایی در گروه همتا)"
        ),
        "تناسب ترکیب دارایی": (
            f"سهام: {number('stock_pct')}٪، اوراق: {number('bond_pct')}٪، "
            f"سپرده: {number('deposit_pct')}٪ (تناسب با ماهیت صندوق)"
        ),
        "حباب": f"حباب قیمتی: {number('price_bubble_pct')}٪، حباب فلز: {number('metal_total_bubble')}٪ (قدر مطلق، کمتر بهتر)",
        "تنوع پرتفوی": f"تمرکز پنج دارایی اول: {number('top5_pct')}٪ (تمرکز کمتر، امتیاز بهتر)",
    }

    rows = []
    for label, column, weight in CRITERIA:
        value = pd.to_numeric(row.get(column), errors="coerce")
        if pd.isna(value):
            continue
        effective_weight = pd.to_numeric(
            row.get(column + " وزن مؤثر", weight), errors="coerce"
        )
        if pd.isna(effective_weight):
            effective_weight = weight
        weighted_points = float(value) * float(effective_weight) / 100
        rows.append({
            "معیار": label,
            "داده‌های ورودی": inputs.get(label, "داده خام در دسترس نیست"),
            "امتیاز معیار از ۱۰۰": float(value),
            "وزن پایه ٪": float(weight),
            "وزن مؤثر خام ٪": float(effective_weight),
            "وزن معیار ٪": float(effective_weight) / float(total_weight) * 100,
            "امتیاز وزنی خام": weighted_points,
            "سهم در امتیاز نهایی": weighted_points / (float(total_weight) / 100),
        })
    return pd.DataFrame(rows)


def final_fund_score(scored, fund_id):
    """امتیاز نهایی را از همان اجزایی می‌سازد که در جدول جزئیات نمایش داده می‌شوند."""
    details = score_breakdown(scored, fund_id)
    if not details.empty:
        return float(details["سهم در امتیاز نهایی"].sum())
    row = scored.loc[scored["id"] == fund_id, "امتیاز"]
    return float(row.iloc[0]) if not row.empty and pd.notna(row.iloc[0]) else float("nan")


def exclusion_report(scored, portfolio, targets, min_coverage=35, min_score=50, min_weight=0.01, exclude_sector=False, conservative=False, redistribute_missing=False, risk_level="متوسط", experienced=False, horizon=None):
    """دلیل ورود یا کنارماندن گروه‌ها و صندوق‌ها را با قواعد ساخت سبد هماهنگ می‌کند."""
    data = scored.copy()
    coverage = pd.to_numeric(data["پوشش داده ٪"], errors="coerce")
    score = pd.to_numeric(data["امتیاز"], errors="coerce")
    eligible = data[(coverage >= min_coverage) & (score >= min_score)].copy()
    if "سبک صندوق" not in eligible:
        eligible["سبک صندوق"] = eligible.apply(fund_strategy, axis=1)
    eligible = eligible[~eligible["نوع دارایی"].isin(["نامشخص", "خصوصی", "پروژه‌ای", "بازارگردانی", "املاک و مستغلات", "جسورانه", "صندوق در صندوق", "تضمین اصل سرمایه", "سایر کالایی", "بازنشستگی"])].copy()
    eligible = eligible[~eligible["سبک صندوق"].isin(["خصوصی", "پروژه‌ای", "بازارگردانی", "املاک و مستغلات", "جسورانه", "صندوق در صندوق", "تضمین اصل سرمایه", "سایر کالایی", "بازنشستگی"])].copy()
    if exclude_sector or conservative:
        eligible = eligible[eligible["سبک صندوق"] != "بخشی"].copy()
    leverage_ok = (risk_level == "ریسک‌پذیر" and experienced
                   and horizon in ["۱ تا ۳ سال", "بیش از ۳ سال"])
    if not leverage_ok:
        eligible = eligible[eligible["سبک صندوق"] != "اهرمـی"].copy()

    raw_counts = data["نوع دارایی"].value_counts().to_dict()
    eligible_counts = eligible["نوع دارایی"].value_counts().to_dict()
    low_score_counts = data[(coverage >= min_coverage) & score.notna() & (score < min_score)]["نوع دارایی"].value_counts().to_dict()
    selected_counts = portfolio["نوع دارایی"].value_counts().to_dict() if not portfolio.empty else {}
    selected_ids = set(pd.to_numeric(portfolio["id"], errors="coerce").dropna().astype(int)) if not portfolio.empty else set()
    selected_groups = set(selected_counts)
    selected_weights = portfolio.groupby("نوع دارایی")["سهم پیشنهادی ٪"].sum().to_dict() if not portfolio.empty else {}
    group_reasons = {}
    for kind, target in targets.items():
        if float(target) < min_weight or kind in selected_groups or eligible_counts.get(kind, 0) == 0:
            continue
        if eligible_counts[kind] * 40 < float(target):
            group_reasons[kind] = "ظرفیت این گروه کافی نبود و وزن آن میان گروه‌های واجد شرایط بازتوزیع شد."
        else:
            group_reasons[kind] = "وزن هدف این گروه با توجه به ظرفیت صندوق‌های واجد شرایط میان گروه‌های مناسب بازتوزیع شد."

    category_rows = []
    for kind, target in targets.items():
        raw_count = int(raw_counts.get(kind, 0))
        eligible_count = int(eligible_counts.get(kind, 0))
        if float(target) < min_weight:
            reason = "وزن هدف این گروه کمتر از حداقل قابل تخصیص است."
        elif raw_count == 0:
            reason = "در داده‌های فعلی هیچ صندوقی به این گروه تحلیلی طبقه‌بندی نشده است."
        elif eligible_count == 0:
            low_coverage = int((data["نوع دارایی"].eq(kind) & (coverage < min_coverage)).sum())
            no_score = int((data["نوع دارایی"].eq(kind) & score.isna()).sum())
            reason = (f"صندوق واجد شرایطی باقی نماند. {low_coverage} صندوق پوشش کمتر از {min_coverage}٪ دارند، "
                      f"{no_score} صندوق امتیاز معتبر ندارند و {int(low_score_counts.get(kind, 0))} صندوق امتیاز کمتر از {min_score} گرفته‌اند.")
        elif kind in group_reasons:
            reason = group_reasons[kind]
        elif kind in selected_groups and selected_weights.get(kind, 0) + 0.001 < float(target):
            reason = "وزن نهایی این گروه به‌دلیل محدودیت ظرفیت کاهش یافته و باقیمانده میان گروه‌های واجد شرایط توزیع شده است."
        elif kind in selected_groups:
            reason = "این گروه با حفظ وزن هدف و سقف ۴۰٪ هر صندوق وارد سبد شده است."
        else:
            reason = "این گروه در ظرفیت نهایی سبد جا نگرفت."
        styles = data.loc[data["نوع دارایی"].eq(kind), "سبک صندوق"] if "سبک صندوق" in data else pd.Series(dtype=str)
        style_summary = "، ".join(f"{label} ({count})" for label, count in styles.value_counts().items())
        category_rows.append({
            "گروه دارایی": kind, "سبک‌های موجود": style_summary,
            "وزن هدف اولیه ٪": round(float(target), 2),
            "تعداد صندوق‌ها": raw_count, "واجد شرایط": eligible_count,
            "ردشده به‌دلیل امتیاز پایین": int(low_score_counts.get(kind, 0)),
            "منتخب": int(selected_counts.get(kind, 0)), "دلیل وضعیت": reason,
        })

    excluded_rows = []
    for _, row in data[~data["id"].isin(selected_ids)].iterrows():
        kind = row["نوع دارایی"]
        cov, val = pd.to_numeric(row.get("پوشش داده ٪"), errors="coerce"), pd.to_numeric(row.get("امتیاز"), errors="coerce")
        target = float(targets.get(kind, 0))
        strategy = row.get("سبک صندوق", fund_strategy(row))
        if strategy in ["خصوصی", "پروژه‌ای", "بازارگردانی", "املاک و مستغلات", "جسورانه", "صندوق در صندوق", "تضمین اصل سرمایه"]:
            reason = "این نوع صندوق در چارچوب فعلی سبد سرمایه‌گذاری قابل اتکا و هم‌جنس با وزن‌های پایه نیست."
        elif strategy == "بخشی" and (exclude_sector or conservative):
            reason = "صندوق بخشی به‌دلیل تمرکز صنعتی برای سطح ریسک محافظه‌کار وارد سبد نمی‌شود."
        elif strategy == "اهرمـی" and not (risk_level == "ریسک‌پذیر" and experienced and horizon in ["۱ تا ۳ سال", "بیش از ۳ سال"]):
            reason = "صندوق اهرمی فقط برای سطح ریسک‌پذیر، سرمایه‌گذار باتجربه و افق حداقل یک‌ساله مجاز است."
        elif pd.isna(cov) or cov < min_coverage:
            reason = f"پوشش داده {0 if pd.isna(cov) else cov:.0f}٪ است و به حداقل {min_coverage}٪ نمی‌رسد."
        elif pd.isna(val):
            reason = "امتیاز چندمعیاره به دلیل نبود داده معتبر کافی محاسبه نشده است."
        elif val < min_score:
            reason = f"امتیاز {val:.1f} کمتر از حداقل کیفیت {min_score} است و وارد سبد نمی‌شود."
        elif target < min_weight:
            reason = "وزن هدف این گروه برای این شخصیت سرمایه‌گذاری ناچیز است."
        elif kind in group_reasons:
            reason = group_reasons[kind]
        elif kind in selected_groups:
            reason = "صندوق‌های منتخب همین گروه امتیاز یا پوشش داده بالاتری داشته‌اند و ظرفیت سبد محدود است."
        else:
            reason = "این گروه در ترکیب هدف یا ظرفیت نهایی سبد قرار نگرفت."
        excluded_rows.append({
            "نماد": row.get("symbol"), "نام صندوق": row.get("name"), "گروه تحلیلی": kind,
            "سبک صندوق": strategy,
            "امتیاز": round(float(val), 2) if pd.notna(val) else None,
            "پوشش داده ٪": round(float(cov), 1) if pd.notna(cov) else None,
            "دلیل انتخاب‌نشدن": reason,
        })
    return pd.DataFrame(category_rows), pd.DataFrame(excluded_rows)
