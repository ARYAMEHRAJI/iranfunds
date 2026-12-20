"""منطق مستقل و قابل‌آزمون برای انتخاب صندوق و نمایش امتیاز معیارها."""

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
    """طبقه‌بندی محافظه‌کارانه صندوق؛ نوع نامعلوم هرگز مختلط فرض نمی‌شود."""
    category = str(row.get("category_name") or "").strip().lower()
    name = str(row.get("name") or "").strip().lower()
    label = f"{category} {name}"
    tokens = label.replace("،", " ").split()

    # صندوق خصوصی نباید به‌دلیل برچسب عمومی منبع، درآمد ثابت یا مختلط فرض شود.
    if any(token.startswith(("خصوصی", "private")) for token in tokens):
        return "خصوصی"

    # فقط نشانه‌های مشخص پروژه‌ای را ملاک قرار می‌دهیم؛ «برق» به‌تنهایی
    # کافی نیست، چون صندوق‌های سهامی صنعت برق هم وجود دارند.
    if any(token.startswith(("پروژه", "خورشیدی")) for token in tokens) or "انرژی تجدیدپذیر" in label:
        return "پروژه‌ای"
    if any(token.startswith(("نقره", "silver")) for token in tokens):
        return "نقره"
    if any(token.startswith(("طلا", "سکه", "gold")) for token in tokens):
        return "طلا"
    if any(word in category for word in ["کالایی", "کالا", "commodity"]):
        return "سایر کالایی"
    if any(word in category for word in ["درآمد ثابت", "اوراق", "ثابت"]):
        return "درآمد ثابت"
    if "مختلط" in category:
        return "مختلط"
    if any(word in category for word in ["سهام", "اهرم", "شاخصی", "بخشی"]):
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


def make_portfolio(scored, targets, min_coverage=35, max_funds=5, min_weight=8):
    """سبد کم‌تعداد می‌سازد و از وزن‌های ناچیز جلوگیری می‌کند."""
    eligible = scored[
        (pd.to_numeric(scored["پوشش داده ٪"], errors="coerce") >= min_coverage)
        & pd.to_numeric(scored["امتیاز"], errors="coerce").notna()
    ].copy()

    available = set(eligible["نوع دارایی"].dropna())
    active = {
        name: float(weight) for name, weight in targets.items()
        if name in available and weight >= min_weight
    }
    active = dict(sorted(active.items(), key=lambda item: item[1], reverse=True)[:max_funds])
    missing = [
        name for name, weight in targets.items()
        if weight > 0 and name not in active
    ]

    if len(active) < 2:
        return pd.DataFrame(), missing

    groups = {}
    for kind, target_weight in active.items():
        group = eligible[eligible["نوع دارایی"] == kind].copy()
        group["امتیاز"] = pd.to_numeric(group["امتیاز"], errors="coerce")
        group["پوشش داده ٪"] = pd.to_numeric(group["پوشش داده ٪"], errors="coerce")
        groups[kind] = group.sort_values(
            ["امتیاز", "پوشش داده ٪"], ascending=[False, False]
        )

    # در صورت وجود دو صندوق هم‌گروه با امتیاز نزدیک، وزن گروه تقسیم می‌شود.
    extra_slots = max(0, max_funds - len(active))
    split_kinds = []
    for kind, target_weight in active.items():
        group = groups[kind]
        if target_weight >= 20 and len(group) >= 2:
            score_gap = float(group.iloc[0]["امتیاز"] - group.iloc[1]["امتیاز"])
            if score_gap <= 15:
                split_kinds.append(kind)
    split_kinds = set(split_kinds[:extra_slots])

    picks = []
    for kind, target_weight in active.items():
        group = groups[kind]
        count = 2 if kind in split_kinds else 1
        # اگر فقط یک صندوق مناسب در گروه وجود دارد، بیش از ۴۰٪ کل سبد به آن نمی‌دهیم.
        # باقی‌مانده تخصیص‌نیافته می‌ماند تا ریسک تمرکز پنهان نشود.
        shares = [target_weight * 0.6, target_weight * 0.4] if count == 2 else [min(target_weight, 40)]
        for position, (_, fund) in enumerate(group.head(count).iterrows()):
            picks.append({
                "id": int(fund["id"]),
                "symbol": fund.get("symbol"),
                "name": fund["name"],
                "category_name": fund.get("category_name"),
                "نوع دارایی": kind,
                "امتیاز": float(fund["امتیاز"]),
                "پوشش داده ٪": float(fund["پوشش داده ٪"]),
                "سهم پیشنهادی ٪": float(shares[position]),
            })

    result = pd.DataFrame(picks)

    # اگر وزن بعضی گروه‌ها به‌دلیل نبود صندوق مناسب خالی ماند،
    # صندوق‌های واجد شرایط دیگر را تا سقف پنج انتخاب اضافه می‌کنیم.
    investable = {"درآمد ثابت", "طلا", "نقره", "سایر کالایی", "سهامی", "مختلط"}
    candidates = eligible[eligible["نوع دارایی"].isin(investable)].copy()
    candidates["امتیاز"] = pd.to_numeric(candidates["امتیاز"], errors="coerce")
    candidates = candidates.sort_values(
        ["امتیاز", "پوشش داده ٪"], ascending=[False, False]
    )
    selected_ids = set(result["id"].tolist()) if not result.empty else set()

    for _, fund in candidates.iterrows():
        if len(result) >= max_funds:
            break
        fund_id = int(fund["id"])
        if fund_id in selected_ids:
            continue
        result = pd.concat([result, pd.DataFrame([{
            "id": fund_id,
            "symbol": fund.get("symbol"),
            "name": fund["name"],
            "category_name": fund.get("category_name"),
            "نوع دارایی": fund["نوع دارایی"],
            "امتیاز": float(fund["امتیاز"]),
            "پوشش داده ٪": float(fund["پوشش داده ٪"]),
            "سهم پیشنهادی ٪": 0.0,
        }])], ignore_index=True)
        selected_ids.add(fund_id)

    # وزن باقی‌مانده را بین صندوق‌های منتخب پخش می‌کنیم تا جمع سبد ۱۰۰٪ شود.
    # سقف هر صندوق ۴۰٪ است، مگر اینکه تعداد صندوق‌های موجود کمتر باشد.
    if not result.empty:
        cap = max(40.0, 100.0 / len(result))
        remaining = max(0.0, 100.0 - float(result["سهم پیشنهادی ٪"].sum()))
        for _ in range(len(result) + 1):
            if remaining <= 0.000001:
                break
            capacity = (cap - result["سهم پیشنهادی ٪"]).clip(lower=0)
            available_rows = capacity[capacity > 0.000001].index.tolist()
            if not available_rows:
                break
            scores = result.loc[available_rows, "امتیاز"].clip(lower=0)
            if float(scores.sum()) <= 0:
                shares = pd.Series(1.0, index=available_rows)
            else:
                shares = scores
            additions = remaining * shares / float(shares.sum())
            additions = pd.concat([additions, capacity.loc[available_rows]], axis=1).min(axis=1)
            result.loc[available_rows, "سهم پیشنهادی ٪"] += additions
            remaining = max(0.0, 100.0 - float(result["سهم پیشنهادی ٪"].sum()))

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
        rows.append({
            "معیار": label,
            "امتیاز معیار از ۱۰۰": float(value),
            "وزن معیار ٪": float(effective_weight),
            "سهم در امتیاز نهایی": float(value) * float(effective_weight) / float(coverage),
        })

    return pd.DataFrame(rows)
