"""منطق مستقل و قابل‌آزمون برای انتخاب صندوق و نمایش امتیاز معیارها."""

import math
import pandas as pd


CRITERIA = [
    ("بازدهی چنددوره‌ای", "امتیاز بازدهی", 25),
    ("نوسان تاریخی", "امتیاز نوسان", 15),
    ("بیشترین افت", "امتیاز افت", 10),
    ("آلفا", "امتیاز آلفا", 10),
    ("تناسب بتا با ریسک", "امتیاز بتا", 10),
    ("اندازه دارایی", "امتیاز اندازه دارایی", 10),
    ("تناسب ترکیب دارایی", "امتیاز ترکیب دارایی", 10),
    ("حباب", "امتیاز حباب", 5),
    ("تنوع پرتفوی", "امتیاز تنوع", 5),
]


def classify_fund(row):
    """نوع صندوق را با اولویت برچسب‌های مشخص منبع تشخیص می‌دهد."""
    category = str(row.get("category_name") or "").strip().lower()
    name = str(row.get("name") or "").strip().lower()
    label = f"{category} {name}"
    tokens = label.replace("،", " ").split()

    if any(token.startswith(("خصوصی", "private")) for token in tokens):
        return "خصوصی"
    if any(token.startswith(("پروژه", "خورشیدی")) for token in tokens) or "انرژی تجدیدپذیر" in label:
        return "پروژه‌ای"
    if any(token.startswith(("نقره", "silver")) for token in tokens):
        return "نقره"
    if any(token.startswith(("طلا", "سکه", "gold")) for token in tokens):
        return "طلا"

    # صندوق اهرمی باید مستقل از سهامی عادی ارزیابی شود.
    if "اهرم" in category or "اهرم" in name or "leveraged" in label:
        return "سهامی اهرمی"

    if any(word in category for word in ["کالایی", "کالا", "commodity"]):
        return "سایر کالایی"
    if any(word in category for word in ["درآمد ثابت", "اوراق", "ثابت"]):
        return "درآمد ثابت"
    if "مختلط" in category:
        return "مختلط"
    if any(word in category for word in ["سهام", "شاخصی", "بخشی"]):
        return "سهامی"

    stock = pd.to_numeric(row.get("stock_pct"), errors="coerce")
    bond = pd.to_numeric(row.get("bond_pct"), errors="coerce")
    deposit = pd.to_numeric(row.get("deposit_pct"), errors="coerce")
    fixed = sum(value for value in [bond, deposit] if pd.notna(value))
    if (pd.notna(bond) or pd.notna(deposit)) and fixed >= 55:
        return "درآمد ثابت"
    if pd.notna(stock) and stock >= 50:
        return "سهامی"
    if pd.notna(stock) and (pd.notna(bond) or pd.notna(deposit)) and 20 <= stock < 50 and 20 <= fixed < 55:
        return "مختلط"
    return "نامشخص"


def _allocate_with_cap(weights, total_weight, cap):
    """وزن یک گروه را متناسب با امتیاز پخش می‌کند و سقف هر صندوق را رعایت می‌کند."""
    weights = pd.Series(weights, dtype=float)
    result = pd.Series(0.0, index=weights.index)
    remaining = float(total_weight)
    for _ in range(len(weights) + 1):
        if remaining <= 0.000001:
            break
        capacity = (cap - result).clip(lower=0)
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


def make_portfolio(scored, targets, min_coverage=35, max_funds=5, min_weight=8):
    """سبد می‌سازد؛ وزن گروه‌های موجود متناسب بازتنظیم و تمرکز هر صندوق محدود می‌شود."""
    eligible = scored[
        (pd.to_numeric(scored["پوشش داده ٪"], errors="coerce") >= min_coverage)
        & pd.to_numeric(scored["امتیاز"], errors="coerce").notna()
    ].copy()
    eligible["امتیاز"] = pd.to_numeric(eligible["امتیاز"], errors="coerce")
    eligible["پوشش داده ٪"] = pd.to_numeric(eligible["پوشش داده ٪"], errors="coerce")

    available = set(eligible["نوع دارایی"].dropna())
    active = {
        name: float(weight) for name, weight in targets.items()
        if name in available and weight >= min_weight
    }
    active = dict(sorted(active.items(), key=lambda item: item[1], reverse=True))
    missing = [name for name, weight in targets.items() if weight > 0 and name not in active]

    # فقط گروه‌هایی می‌مانند که تعداد صندوق کافی برای رعایت سقف تمرکز دارند.
    while len(active) >= 2:
        total_target = sum(active.values())
        cap = 50.0 if len(active) == 2 and all(weight * 100 / total_target <= 50 for weight in active.values()) else 40.0
        required = {
            kind: max(1, int(math.ceil((weight / total_target * 100) / cap)))
            for kind, weight in active.items()
        }
        too_large = [
            kind for kind, count in required.items()
            if len(eligible[eligible["نوع دارایی"] == kind]) < count
        ]
        if not too_large and sum(required.values()) <= max_funds:
            break
        # اگر یک گروه صندوق کافی برای رعایت سقف ندارد، همان گروه حذف می‌شود.
        # در غیر این صورت کوچک‌ترین گروه برای جا شدن در سقف تعداد حذف می‌شود.
        removed = min(too_large, key=active.get) if too_large else min(active, key=active.get)
        active.pop(removed)
        if removed not in missing:
            missing.append(removed)

    if len(active) < 2:
        return pd.DataFrame(), missing

    total_target = sum(active.values())
    group_weights = {kind: weight * 100 / total_target for kind, weight in active.items()}
    cap = 50.0 if len(active) == 2 and all(weight <= 50 for weight in group_weights.values()) else 40.0
    counts = {
        kind: max(1, int(math.ceil(weight / cap)))
        for kind, weight in group_weights.items()
    }

    # ظرفیت اضافه را فقط برای تنوع‌بخشی به گروه‌های بزرگ و صندوق‌های هم‌امتیاز مصرف می‌کنیم.
    slots = max_funds - sum(counts.values())
    optional = []
    for kind, weight in group_weights.items():
        group = eligible[eligible["نوع دارایی"] == kind].sort_values(
            ["امتیاز", "پوشش داده ٪"], ascending=[False, False]
        )
        if counts[kind] == 1 and weight >= 20 and len(group) >= 2:
            gap = float(group.iloc[0]["امتیاز"] - group.iloc[1]["امتیاز"])
            if gap <= 15:
                optional.append(kind)
    for kind in optional if sum(counts.values()) > 2 else []:
        if slots <= 0:
            break
        counts[kind] += 1
        slots -= 1

    # سقف ۵۰ درصد فقط برای سبد دقیقاً دوصندوقی مجاز است.
    cap = 50.0 if sum(counts.values()) == 2 else 40.0
    picks = []
    for kind, group_weight in group_weights.items():
        group = eligible[eligible["نوع دارایی"] == kind].sort_values(
            ["امتیاز", "پوشش داده ٪"], ascending=[False, False]
        ).head(counts[kind])
        if len(group) < counts[kind]:
            continue
        fund_weights = _allocate_with_cap(
            group["امتیاز"].clip(lower=0).set_axis(group["id"].astype(int)),
            total_weight=group_weight,
            cap=cap,
        )
        for _, fund in group.iterrows():
            fund_id = int(fund["id"])
            share = float(fund_weights.loc[fund_id])
            picks.append({
                "id": fund_id,
                "symbol": fund.get("symbol"),
                "name": fund["name"],
                "category_name": fund.get("category_name"),
                "نوع دارایی": kind,
                "امتیاز": float(fund["امتیاز"]),
                "پوشش داده ٪": float(fund["پوشش داده ٪"]),
                "سهم پیشنهادی ٪": share,
            })

    result = pd.DataFrame(picks)
    if result.empty:
        return result, missing
    result = result[result["سهم پیشنهادی ٪"] > 0].sort_values(
        "سهم پیشنهادی ٪", ascending=False
    ).reset_index(drop=True)
    return result, missing


def score_breakdown(scored, fund_id):
    """امتیاز معیارها و سهم وزنی آن‌ها را دقیقاً از خروجی مدل می‌سازد."""
    selected = scored[scored["id"] == fund_id]
    if selected.empty:
        return pd.DataFrame()

    row = selected.iloc[0]
    coverage = pd.to_numeric(row.get("پوشش داده ٪"), errors="coerce")
    if pd.isna(coverage) or coverage <= 0:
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
            "وزن معیار ٪": float(effective_weight),
            "امتیاز وزنی خام": weighted_points,
            "سهم در امتیاز نهایی": weighted_points / (float(coverage) / 100),
        })
    return pd.DataFrame(rows)
