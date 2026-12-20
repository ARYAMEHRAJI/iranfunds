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

    total_weight = sum(active.values())
    picks = []
    for kind, target_weight in active.items():
        group = eligible[eligible["نوع دارایی"] == kind].copy()
        group["امتیاز"] = pd.to_numeric(group["امتیاز"], errors="coerce")
        group["پوشش داده ٪"] = pd.to_numeric(group["پوشش داده ٪"], errors="coerce")
        best = group.sort_values(
            ["امتیاز", "پوشش داده ٪"], ascending=[False, False]
        ).iloc[0]

        picks.append({
            "id": int(best["id"]),
            "symbol": best.get("symbol"),
            "name": best["name"],
            "category_name": best.get("category_name"),
            "نوع دارایی": kind,
            "امتیاز": float(best["امتیاز"]),
            "پوشش داده ٪": float(best["پوشش داده ٪"]),
            "سهم پیشنهادی ٪": float(target_weight),
        })

    result = pd.DataFrame(picks).sort_values(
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
