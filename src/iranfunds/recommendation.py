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


def make_portfolio(scored, targets, min_coverage=35, min_score=50, max_funds=5, min_weight=0.01,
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
    mixed = eligible["نوع دارایی"].eq("مختلط")
    stock_data = pd.to_numeric(eligible["stock_pct"], errors="coerce") if "stock_pct" in eligible else pd.Series(index=eligible.index, dtype=float)
    bond_data = pd.to_numeric(eligible["bond_pct"], errors="coerce") if "bond_pct" in eligible else pd.Series(index=eligible.index, dtype=float)
    deposit_data = pd.to_numeric(eligible["deposit_pct"], errors="coerce") if "deposit_pct" in eligible else pd.Series(index=eligible.index, dtype=float)
    mixed_data = stock_data.notna() & (bond_data.notna() | deposit_data.notna())
    eligible = eligible[~mixed | mixed_data].copy()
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
        if sum(len(group) for group in chosen.values()) <= max_funds:
            active = allocations.to_dict()
            break
        removed = min(active, key=active.get)
        active.pop(removed)
        missing.append(removed)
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


def score_breakdown(scored, fund_id):
    """امتیاز معیارها و سهم وزنی آن‌ها را دقیقاً از خروجی مدل می‌سازد."""
    selected = scored[scored["id"] == fund_id]
    if selected.empty:
        return pd.DataFrame()

    row = selected.iloc[0]
    coverage = pd.to_numeric(row.get("پوشش داده ٪"), errors="coerce")
    total_weight = pd.to_numeric(row.get("مجموع وزن مؤثر", coverage * 0.75), errors="coerce")
    if pd.isna(coverage) or coverage <= 0 or pd.isna(total_weight) or total_weight <= 0:
        return pd.DataFrame()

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
            "امتیاز معیار از ۱۰۰": float(value),
            "وزن پایه ٪": float(weight),
            "وزن مؤثر خام ٪": float(effective_weight),
            "وزن معیار ٪": float(effective_weight) / float(total_weight) * 100,
            "امتیاز وزنی خام": weighted_points,
            "سهم در امتیاز نهایی": weighted_points / (float(total_weight) / 100),
        })
    return pd.DataFrame(rows)


def exclusion_report(scored, portfolio, targets, min_coverage=35, min_score=50, max_funds=5, min_weight=0.01, exclude_sector=False, conservative=False, redistribute_missing=False, risk_level="متوسط", experienced=False, horizon=None):
    """دلیل ورود یا کنارماندن گروه‌ها و صندوق‌ها را با قواعد ساخت سبد هماهنگ می‌کند."""
    data = scored.copy()
    coverage = pd.to_numeric(data["پوشش داده ٪"], errors="coerce")
    score = pd.to_numeric(data["امتیاز"], errors="coerce")
    eligible = data[(coverage >= min_coverage) & (score >= min_score)].copy()
    if "سبک صندوق" not in eligible:
        eligible["سبک صندوق"] = eligible.apply(fund_strategy, axis=1)
    eligible = eligible[~eligible["نوع دارایی"].isin(["نامشخص", "خصوصی", "پروژه‌ای", "بازارگردانی", "املاک و مستغلات", "جسورانه", "صندوق در صندوق", "تضمین اصل سرمایه", "سایر کالایی", "بازنشستگی"])].copy()
    mixed = eligible["نوع دارایی"].eq("مختلط")
    stock_data = pd.to_numeric(eligible["stock_pct"], errors="coerce") if "stock_pct" in eligible else pd.Series(index=eligible.index, dtype=float)
    bond_data = pd.to_numeric(eligible["bond_pct"], errors="coerce") if "bond_pct" in eligible else pd.Series(index=eligible.index, dtype=float)
    deposit_data = pd.to_numeric(eligible["deposit_pct"], errors="coerce") if "deposit_pct" in eligible else pd.Series(index=eligible.index, dtype=float)
    mixed_data = stock_data.notna() & (bond_data.notna() | deposit_data.notna())
    eligible = eligible[~mixed | mixed_data].copy()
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
        if len(portfolio) >= max_funds:
            group_reasons[kind] = "ظرفیت پنج صندوق تکمیل شده و این گروه نسبت به گروه‌های منتخب وزن هدف کمتری داشته است."
        elif eligible_counts[kind] * 40 < float(target):
            group_reasons[kind] = "ظرفیت این گروه کافی نبود و وزن آن میان گروه‌های واجد شرایط بازتوزیع شد."
        else:
            group_reasons[kind] = "این گروه به‌دلیل محدودیت تعداد صندوق‌ها و اولویت وزن هدف انتخاب نشد."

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
        stock_pct = pd.to_numeric(row.get("stock_pct"), errors="coerce")
        strategy = row.get("سبک صندوق", fund_strategy(row))
        if strategy in ["خصوصی", "پروژه‌ای", "بازارگردانی", "املاک و مستغلات", "جسورانه", "صندوق در صندوق", "تضمین اصل سرمایه"]:
            reason = "این نوع صندوق در چارچوب فعلی سبد سرمایه‌گذاری قابل اتکا و هم‌جنس با وزن‌های پایه نیست."
        elif strategy == "مختلط":
            reason = "ترکیب واقعی دارایی صندوق برای تفکیک سهم سهام و درآمد ثابت هنوز به‌طور کامل تحلیل نشده است."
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
        elif conservative and kind == "مختلط" and (pd.isna(stock_pct) or stock_pct > 25):
            reason = "ترکیب دارایی صندوق مختلط نامشخص است یا سهم سهام آن بیش از ۲۵٪ است."
        elif target < min_weight:
            reason = "وزن هدف این گروه برای این شخصیت سرمایه‌گذاری ناچیز است."
        elif kind in group_reasons:
            reason = group_reasons[kind]
        elif kind in selected_groups:
            reason = "صندوق‌های منتخب همین گروه امتیاز یا پوشش داده بالاتری داشته‌اند و ظرفیت سبد محدود است."
        else:
            reason = "این گروه در ترکیب هدف یا ظرفیت پنج‌صندوقی سبد قرار نگرفت."
        excluded_rows.append({
            "نماد": row.get("symbol"), "نام صندوق": row.get("name"), "گروه تحلیلی": kind,
            "سبک صندوق": strategy,
            "امتیاز": round(float(val), 2) if pd.notna(val) else None,
            "پوشش داده ٪": round(float(cov), 1) if pd.notna(cov) else None,
            "دلیل انتخاب‌نشدن": reason,
        })
    return pd.DataFrame(category_rows), pd.DataFrame(excluded_rows)
