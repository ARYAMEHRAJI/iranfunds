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


def _is_sector_fund(row):
    """صندوق‌های متمرکز بر یک صنعت را حتی بدون واژه بخشی شناسایی می‌کند."""
    category = str(row.get("category_name") or "").strip().lower()
    name = str(row.get("name") or "").strip().lower()
    markers = ["بخشی", "صنعت", "پتروشیمی", "فلزات", "پالایشی", "بانکی",
               "دارویی", "سیمانی", "زراعت", "خودرو", "فناوری", "برق"]
    return any(word in category or word in name for word in markers)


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


def make_portfolio(scored, targets, min_coverage=35, min_score=50, max_funds=5, min_weight=0.01,
                   exclude_sector=False, conservative=False, redistribute_missing=True):
    """سبد را بدون وجه نقد و با توزیع مجدد کنترل‌شده می‌سازد."""
    eligible = scored[
        (pd.to_numeric(scored["پوشش داده ٪"], errors="coerce") >= min_coverage)
        & (pd.to_numeric(scored["امتیاز"], errors="coerce") >= min_score)
    ].copy()
    eligible["امتیاز"] = pd.to_numeric(eligible["امتیاز"], errors="coerce")
    eligible["پوشش داده ٪"] = pd.to_numeric(eligible["پوشش داده ٪"], errors="coerce")
    if exclude_sector:
        eligible = eligible[~eligible.apply(_is_sector_fund, axis=1)].copy()
    if conservative:
        stock = pd.to_numeric(eligible.get("stock_pct", pd.Series(index=eligible.index, dtype=float)), errors="coerce")
        risky_mixed = (eligible["نوع دارایی"] == "مختلط") & (stock.isna() | (stock > 25))
        eligible = eligible[~risky_mixed].copy()

    # صندوق مختلط تا زمانی که ترکیب واقعی آن به اجزای دارایی تفکیک نشده، انتخاب نمی‌شود.
    eligible = eligible[~eligible["نوع دارایی"].isin(["مختلط", "نامشخص", "خصوصی", "پروژه‌ای"])].copy()
    available = set(eligible["نوع دارایی"].dropna())
    active = {kind: float(weight) for kind, weight in targets.items()
              if float(weight) >= min_weight and kind in available}
    missing = [kind for kind, weight in targets.items()
               if float(weight) >= min_weight and kind not in active]

    if not active:
        return pd.DataFrame(), list(targets)

    # اگر گروهی صندوق مناسب نداشت، وزن آن فقط بین گروه‌های واجد شرایط و
    # متناسب با وزن هدف آن‌ها پخش می‌شود؛ گروه‌های فاقد صندوق وزن نمی‌گیرند.
    if redistribute_missing:
        total = sum(active.values())
        active = {kind: weight * 100 / total for kind, weight in active.items()}

    # سقف تعداد صندوق‌ها و سقف ۴۰ درصد برای هر صندوق هم‌زمان رعایت می‌شوند.
    while active:
        counts = {
            kind: min(len(eligible[eligible["نوع دارایی"] == kind]),
                      max(1, int(math.ceil(weight / 40.0))))
            for kind, weight in active.items()
        }
        while sum(counts.values()) > max_funds:
            removed = min(active, key=active.get)
            active.pop(removed)
            missing.append(removed)
            if not active:
                return pd.DataFrame(), list(dict.fromkeys(missing))
            total = sum(active.values())
            active = {kind: weight * 100 / total for kind, weight in active.items()}
            counts = {
                kind: min(len(eligible[eligible["نوع دارایی"] == kind]),
                          max(1, int(math.ceil(weight / 40.0))))
                for kind, weight in active.items()
            }
        # اگر ظرفیت یک گروه به سقف ۴۰٪ رسید، باقیمانده بین سایر گروه‌ها توزیع می‌شود.
        capacities = {kind: counts[kind] * 40.0 for kind in active}
        if sum(capacities.values()) >= 100:
            break
        removed = min(active, key=active.get)
        active.pop(removed)
        missing.append(removed)
        if not active:
            return pd.DataFrame(), list(dict.fromkeys(missing))
        total = sum(active.values())
        active = {kind: weight * 100 / total for kind, weight in active.items()}

    picks = []
    for kind, group_weight in active.items():
        group = eligible[eligible["نوع دارایی"] == kind].sort_values(
            ["امتیاز", "پوشش داده ٪"], ascending=[False, False]
        ).head(counts[kind])
        fund_weights = _allocate_with_cap(
            group["امتیاز"].clip(lower=0).set_axis(group["id"].astype(int)),
            total_weight=group_weight, cap=40.0,
        )
        for _, fund in group.iterrows():
            fund_id = int(fund["id"])
            weight = float(fund_weights.loc[fund_id])
            if weight > 0:
                picks.append({
                    "id": fund_id, "symbol": fund.get("symbol"), "name": fund["name"],
                    "category_name": fund.get("category_name"), "نوع دارایی": kind,
                    "امتیاز": float(fund["امتیاز"]),
                    "پوشش داده ٪": float(fund["پوشش داده ٪"]),
                    "سهم پیشنهادی ٪": weight,
                })
    result = pd.DataFrame(picks)
    if result.empty:
        return result, list(dict.fromkeys(missing))
    # خطای اعشاری اصلاح می‌شود تا مجموع سبد دقیقاً ۱۰۰ درصد باشد.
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
            "وزن پایه ٪": float(weight),
            "وزن مؤثر خام ٪": float(effective_weight),
            "وزن معیار ٪": float(effective_weight) / float(coverage) * 100,
            "امتیاز وزنی خام": weighted_points,
            "سهم در امتیاز نهایی": weighted_points / (float(coverage) / 100),
        })
    return pd.DataFrame(rows)


def exclusion_report(scored, portfolio, targets, min_coverage=35, min_score=50, max_funds=5, min_weight=0.01, exclude_sector=False, conservative=False, redistribute_missing=False):
    """دلیل ورود یا کنارماندن گروه‌ها و صندوق‌ها را با قواعد ساخت سبد هماهنگ می‌کند."""
    data = scored.copy()
    coverage = pd.to_numeric(data["پوشش داده ٪"], errors="coerce")
    score = pd.to_numeric(data["امتیاز"], errors="coerce")
    eligible = data[(coverage >= min_coverage) & (score >= min_score)].copy()
    if exclude_sector:
        eligible = eligible[~eligible.apply(_is_sector_fund, axis=1)].copy()
    if conservative:
        stock = pd.to_numeric(eligible.get("stock_pct", pd.Series(index=eligible.index, dtype=float)), errors="coerce")
        risky_mixed = (eligible["نوع دارایی"] == "مختلط") & (stock.isna() | (stock > 25))
        eligible = eligible[~risky_mixed].copy()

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
            group_reasons[kind] = "ظرفیت صندوق‌های واجد شرایط برای پوشش وزن هدف کافی نبود؛ کمبود به گروه پرریسک‌تر منتقل نشد."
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
            reason = "ظرفیت صندوق‌های واجد شرایط برای پوشش کامل وزن هدف کافی نبود؛ باقیمانده به گروه پرریسک‌تر منتقل نشد."
        elif kind in selected_groups:
            reason = "این گروه با حفظ وزن هدف و سقف ۴۰٪ هر صندوق وارد سبد شده است."
        else:
            reason = "این گروه در ظرفیت نهایی سبد جا نگرفت."
        category_rows.append({
            "گروه دارایی": kind, "وزن هدف اولیه ٪": round(float(target), 2),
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
        if exclude_sector and _is_sector_fund(row):
            reason = "صندوق بخشی یا متمرکز بر یک صنعت است و برای پروفایل محافظه‌کار انتخاب نمی‌شود."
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
            "امتیاز": round(float(val), 2) if pd.notna(val) else None,
            "پوشش داده ٪": round(float(cov), 1) if pd.notna(cov) else None,
            "دلیل انتخاب‌نشدن": reason,
        })
    return pd.DataFrame(category_rows), pd.DataFrame(excluded_rows)
