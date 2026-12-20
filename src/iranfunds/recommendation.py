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


def _redistribute_by_risk(active, amount, eligible, targets, max_group_weight=70):
    """وزن آزاد را با توجه به ریسک واقعی و کیفیت گروه‌های باقی‌مانده پخش می‌کند."""
    if amount <= 0 or not active:
        return
    levels = {"درآمد ثابت": 0.05, "مختلط": 0.40, "طلا": 0.55, "نقره": 0.75,
              "سایر کالایی": 0.70, "سهامی": 0.85, "سهامی اهرمی": 1.0}
    total = sum(float(v) for v in targets.values())
    appetite = sum(float(v) * levels.get(k, 0.65) for k, v in targets.items()) / total if total else 0.5
    scores = {}
    for kind in active:
        group = eligible[eligible["نوع دارایی"] == kind]
        quality = pd.to_numeric(group["امتیاز"], errors="coerce").median()
        vol_data = group["نوسان تاریخی"] if "نوسان تاریخی" in group else pd.Series(dtype=float)
        dd_data = group["بیشترین افت ٪"] if "بیشترین افت ٪" in group else pd.Series(dtype=float)
        vol = pd.to_numeric(vol_data, errors="coerce").median()
        dd = pd.to_numeric(dd_data, errors="coerce").abs().median()
        vol_risk = min(1.0, float(vol) * math.sqrt(252) / 0.60) if pd.notna(vol) else 0.5
        dd_risk = min(1.0, float(dd) / 60) if pd.notna(dd) else 0.5
        observed = 0.6 * vol_risk + 0.4 * dd_risk
        fit = max(0.05, 1 - abs(observed - appetite))
        quality_score = max(1.0, float(quality) if pd.notna(quality) else 1.0)
        # گروهی که ظرفیت صندوقی آن پر شده، وزن جدید دریافت نمی‌کند.
        capacity = min(len(group), 5) * 40.0
        fund_capacity = max(0.0, capacity - float(active[kind]))
        group_capacity = max(0.0, max_group_weight - float(active[kind]))
        scores[kind] = quality_score * fit * min(fund_capacity, group_capacity)
    total_score = sum(scores.values())
    if total_score:
        for kind, score in scores.items():
            active[kind] += float(amount) * score / total_score


def _cap_group_weights(active, eligible, targets, cap):
    """تمرکز هر گروه را محدود و وزن اضافه را بین گروه‌های دیگر پخش می‌کند."""
    for kind in list(active):
        extra = max(0.0, float(active[kind]) - cap)
        if extra:
            active[kind] = cap
            _redistribute_by_risk(active, extra, eligible, targets, cap)


def make_portfolio(scored, targets, min_coverage=35, min_score=50, max_funds=5, min_weight=0.01,
                   exclude_sector=False, conservative=False, redistribute_missing=True):
    """سبد را با سقف تمرکز می‌سازد و وزن گروه‌های فاقد گزینه را بازتوزیع می‌کند."""
    eligible = scored[
        (pd.to_numeric(scored["پوشش داده ٪"], errors="coerce") >= min_coverage)
        & (pd.to_numeric(scored["امتیاز"], errors="coerce") >= min_score)
    ].copy()
    eligible["امتیاز"] = pd.to_numeric(eligible["امتیاز"], errors="coerce")
    eligible["پوشش داده ٪"] = pd.to_numeric(eligible["پوشش داده ٪"], errors="coerce")

    if exclude_sector:
        eligible = eligible[~eligible.apply(_is_sector_fund, axis=1)].copy()

    if conservative:
        # صندوق مختلط بدون اطلاعات ترکیب دارایی یا با سهام بیش از ۲۵٪، کم‌ریسک فرض نمی‌شود.
        stock = pd.to_numeric(eligible.get("stock_pct", pd.Series(index=eligible.index, dtype=float)), errors="coerce")
        risky_mixed = (eligible["نوع دارایی"] == "مختلط") & (stock.isna() | (stock > 25))
        eligible = eligible[~risky_mixed].copy()

    available = set(eligible["نوع دارایی"].dropna())
    active = {
        name: float(weight) for name, weight in targets.items()
        if name in available and weight >= min_weight
    }
    missing = [name for name, weight in targets.items() if weight > 0 and name not in active]
    max_group_weight = 80.0 if conservative else 70.0
    _cap_group_weights(active, eligible, targets, max_group_weight)

    # وزن گروه‌های فاقد گزینه بر اساس ریسک و کیفیت گروه‌های در دسترس بازتوزیع می‌شود.
    if redistribute_missing:
        _redistribute_by_risk(active, sum(float(targets[k]) for k in missing), eligible, targets, max_group_weight)

    # برای جلوگیری از تمرکز کامل، سبد باید دست‌کم دو گروه دارایی داشته باشد.
    if len(active) < 2:
        return pd.DataFrame(), missing

    # وزن گروه‌های فاقد صندوق واجد شرایط میان گروه‌های باقی‌مانده بازتوزیع می‌شود.
    while len(active) >= 2:
        total_target = sum(active.values()) if redistribute_missing else 100.0
        if len(active) == 1:
            only_kind = next(iter(active))
            available_count = len(eligible[eligible["نوع دارایی"] == only_kind])
            cap = 50.0 if available_count == 2 else 40.0
        else:
            cap = 50.0 if redistribute_missing and len(active) == 2 and all(
                weight * 100 / total_target <= 50 for weight in active.values()
            ) else 40.0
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
        removed = min(too_large, key=active.get) if too_large else min(active, key=active.get)
        removed_weight = float(active.pop(removed))
        if redistribute_missing:
            _redistribute_by_risk(active, removed_weight, eligible, targets, max_group_weight)
        if removed not in missing:
            missing.append(removed)

    if len(active) < 2:
        missing.extend(kind for kind in active if kind not in missing)
        return pd.DataFrame(), missing

    total_target = sum(active.values()) if redistribute_missing else 100.0
    group_weights = {
        kind: (weight * 100 / total_target if redistribute_missing else weight)
        for kind, weight in active.items()
    }
    if len(group_weights) == 1:
        only_kind = next(iter(group_weights))
        group_cap = 50.0 if len(eligible[eligible["نوع دارایی"] == only_kind]) == 2 else 40.0
    else:
        group_cap = 50.0 if redistribute_missing and len(group_weights) == 2 and all(
            weight <= 50 for weight in group_weights.values()
        ) else 40.0
    counts = {
        kind: max(1, int(math.ceil(weight / group_cap)))
        for kind, weight in group_weights.items()
    }

    # ظرفیت خالی فقط برای تنوع‌بخشی به گروه‌های بزرگ و صندوق‌های هم‌امتیاز استفاده می‌شود.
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
    for kind in optional:
        if slots <= 0:
            break
        counts[kind] += 1
        slots -= 1

    # سقف هر صندوق ۴۰٪ است. فقط در سبد دوصندوقیِ بازتوزیع‌شده، سقف ۵۰٪ مجاز است.
    cap = 50.0 if redistribute_missing and sum(counts.values()) == 2 else 40.0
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
            picks.append({
                "id": fund_id, "symbol": fund.get("symbol"), "name": fund["name"],
                "category_name": fund.get("category_name"), "نوع دارایی": kind,
                "امتیاز": float(fund["امتیاز"]),
                "پوشش داده ٪": float(fund["پوشش داده ٪"]),
                "سهم پیشنهادی ٪": float(fund_weights.loc[fund_id]),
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
            "وزن پایه ٪": float(weight),
            "وزن مؤثر خام ٪": float(effective_weight),
            "وزن معیار ٪": float(effective_weight) / float(coverage) * 100,
            "امتیاز وزنی خام": weighted_points,
            "سهم در امتیاز نهایی": weighted_points / (float(coverage) / 100),
        })
    return pd.DataFrame(rows)


def exclusion_report(scored, portfolio, targets, min_coverage=35, min_score=50, max_funds=5, min_weight=0.01, exclude_sector=False, conservative=False, redistribute_missing=True):
    """علت کنارماندن گروه‌ها و تک‌تک صندوق‌ها را بر اساس قواعد واقعی انتخاب توضیح می‌دهد."""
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
    active = {
        name: float(weight) for name, weight in targets.items()
        if name in eligible_counts and weight >= min_weight
    }
    missing = [name for name, weight in targets.items() if weight > 0 and name not in active]
    max_group_weight = 80.0 if conservative else 70.0
    _cap_group_weights(active, eligible, targets, max_group_weight)
    if redistribute_missing:
        _redistribute_by_risk(active, sum(float(targets[k]) for k in missing), eligible, targets, max_group_weight)
    group_reasons = {}

    # همان محدودیت‌های تابع ساخت سبد را مرحله‌به‌مرحله اعمال می‌کنیم.
    while len(active) >= 2:
        total_target = sum(active.values())
        cap = 50.0 if len(active) == 2 and all(
            weight * 100 / total_target <= 50 for weight in active.values()
        ) else 40.0
        required = {
            kind: max(1, int(math.ceil((weight / total_target * 100) / cap)))
            for kind, weight in active.items()
        }
        too_large = [
            kind for kind, count in required.items()
            if eligible_counts.get(kind, 0) < count
        ]
        if not too_large and sum(required.values()) <= max_funds:
            break
        if too_large:
            removed = min(too_large, key=active.get)
            group_reasons[removed] = (
                f"برای پوشش وزن هدف این گروه با سقف {cap:.0f}٪، "
                f"حداقل {required[removed]} صندوق لازم بود، اما فقط "
                f"{eligible_counts.get(removed, 0)} صندوق واجد شرایط وجود داشت."
            )
        else:
            removed = min(active, key=active.get)
            group_reasons[removed] = (
                f"با حفظ این گروه، تعداد صندوق‌های لازم از سقف {max_funds} صندوق بیشتر می‌شد؛ "
                "بنابراین گروه با وزن هدف کوچک‌تر کنار گذاشته شد."
            )
        removed_weight = float(active.pop(removed))
        if redistribute_missing:
            _redistribute_by_risk(active, removed_weight, eligible, targets, max_group_weight)

    if len(active) < 2:
        for kind in active:
            group_reasons[kind] = (
                "پس از اعمال حداقل کیفیت و محدودیت تمرکز، کمتر از دو گروه مستقل باقی ماند؛ "
                "برای جلوگیری از تمرکز، سبد متنوع تشکیل نشد."
            )
        active.clear()

    selected_ids = set()
    selected_counts = {}
    if not portfolio.empty:
        selected_ids = set(pd.to_numeric(portfolio["id"], errors="coerce").dropna().astype(int))
        selected_counts = portfolio["نوع دارایی"].value_counts().to_dict()

    category_rows = []
    for kind, target in targets.items():
        raw_count = int(raw_counts.get(kind, 0))
        eligible_count = int(eligible_counts.get(kind, 0))
        if target <= 0:
            reason = "در ترکیب هدف این سطح ریسک، وزنی برای این گروه تعیین نشده است."
        elif raw_count == 0:
            reason = "در داده‌های فعلی هیچ صندوقی به این گروه تحلیلی طبقه‌بندی نشده است."
        elif eligible_count == 0:
            low_coverage = int((data["نوع دارایی"].eq(kind) & (coverage < min_coverage)).sum())
            no_score = int((data["نوع دارایی"].eq(kind) & score.isna()).sum())
            low_quality = int(low_score_counts.get(kind, 0))
            reason = (
                f"صندوق واجد شرایطی باقی نماند. {low_coverage} صندوق پوشش داده کمتر از "
                f"{min_coverage}٪ دارند، {no_score} صندوق امتیاز معتبر ندارند و "
                f"{low_quality} صندوق امتیاز کمتر از حداقل {min_score} گرفته‌اند."
            )
        elif kind in group_reasons:
            reason = group_reasons[kind]
        elif kind not in active:
            reason = "این گروه در ترکیب هدف یا ظرفیت نهایی سبد قرار نگرفت."
        else:
            reason = "این گروه وارد سبد شده است."
        category_rows.append({
            "گروه دارایی": kind, "وزن هدف اولیه ٪": round(float(target), 2),
            "تعداد صندوق‌ها": raw_count, "واجد شرایط": eligible_count,
            "ردشده به‌دلیل امتیاز پایین": int(low_score_counts.get(kind, 0)),
            "منتخب": int(selected_counts.get(kind, 0)), "دلیل وضعیت": reason,
        })

    selected = data[data["id"].isin(selected_ids)]
    excluded_rows = []
    for _, row in data[~data["id"].isin(selected_ids)].iterrows():
        kind = row["نوع دارایی"]
        cov = pd.to_numeric(row.get("پوشش داده ٪"), errors="coerce")
        val = pd.to_numeric(row.get("امتیاز"), errors="coerce")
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
            reason = "ترکیب دارایی صندوق مختلط نامشخص است یا سهم سهام آن بیش از ۲۵٪ است، بنابراین برای سبد محافظه‌کار انتخاب نمی‌شود."
        elif target <= 0:
            reason = "برای این گروه در ترکیب هدف این سطح ریسک وزن در نظر گرفته نشده است."
        elif kind in group_reasons:
            reason = group_reasons[kind]
        elif kind in active:
            reason = (
                f"در گروه {kind}، صندوق‌های منتخب امتیاز و/یا پوشش داده بالاتری داشتند "
                "و ظرفیت سبد حداکثر ۵ صندوق است."
            )
        else:
            reason = "این گروه پس از اعمال محدودیت‌های ترکیب و تمرکز وارد سبد نهایی نشد."
        excluded_rows.append({
            "نماد": row.get("symbol"), "نام صندوق": row.get("name"),
            "گروه تحلیلی": kind, "امتیاز": round(float(val), 2) if pd.notna(val) else None,
            "پوشش داده ٪": round(float(cov), 1) if pd.notna(cov) else None,
            "دلیل انتخاب‌نشدن": reason,
        })

    return pd.DataFrame(category_rows), pd.DataFrame(excluded_rows)
