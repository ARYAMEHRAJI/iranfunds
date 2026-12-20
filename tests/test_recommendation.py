import pandas as pd

from iranfunds.recommendation import classify_fund, exclusion_report, make_portfolio, score_breakdown


def sample_funds():
    rows = []
    for i, kind in enumerate(["درآمد ثابت", "طلا", "نقره", "سایر کالایی", "سهامی", "مختلط"], 1):
        for offset, score in [(0, 90 - i), (10, 60 - i)]:
            rows.append({
                "id": i + offset, "symbol": f"F{i + offset}", "name": f"صندوق {i + offset}",
                "category_name": kind, "نوع دارایی": kind,
                "امتیاز": score, "پوشش داده ٪": 80,
            })
    rows.append({"id": 21, "symbol": "FIX3", "name": "صندوق درآمد ثابت سوم",
                 "category_name": "درآمد ثابت", "نوع دارایی": "درآمد ثابت",
                 "امتیاز": 85, "پوشش داده ٪": 80})
    return pd.DataFrame(rows)


def test_conservative_budget_is_not_redistributed_to_risky_assets():
    data = sample_funds()
    targets = {"درآمد ثابت": 92, "طلا": 4, "سهامی": 4}
    result, _ = make_portfolio(data, targets, conservative=True)
    weights = result.groupby("نوع دارایی")["سهم پیشنهادی ٪"].sum()
    assert weights["درآمد ثابت"] == 92
    assert weights["طلا"] == 4
    assert weights["سهامی"] == 4
    assert result["سهم پیشنهادی ٪"].sum() == 100
    assert result["سهم پیشنهادی ٪"].max() <= 40


def test_missing_capacity_remains_unallocated():
    data = sample_funds()
    data = data[data["نوع دارایی"] == "درآمد ثابت"].head(2)
    result, missing = make_portfolio(data, {"درآمد ثابت": 92, "طلا": 8}, conservative=True)
    assert result["سهم پیشنهادی ٪"].sum() == 80
    assert "طلا" in missing
    assert result["سهم پیشنهادی ٪"].max() == 40


def test_single_asset_group_is_allowed_when_profile_requires_it():
    data = sample_funds()
    data = data[data["نوع دارایی"] == "درآمد ثابت"].head(2)
    result, _ = make_portfolio(data, {"درآمد ثابت": 92})
    assert not result.empty
    assert result["سهم پیشنهادی ٪"].sum() == 80
    assert result["سهم پیشنهادی ٪"].max() <= 40


def test_five_fund_limit_drops_lowest_target_groups_without_redistribution():
    data = sample_funds()
    targets = {"درآمد ثابت": 80, "طلا": 10, "سهامی": 7, "مختلط": 1, "نقره": 2}
    result, missing = make_portfolio(data, targets)
    assert len(result) <= 5
    assert result["سهم پیشنهادی ٪"].sum() <= 100
    assert "مختلط" in missing


def test_score_breakdown_matches_final_score():
    row = {
        "id": 1, "پوشش داده ٪": 100, "امتیاز": 75,
        "امتیاز بازدهی": 80, "امتیاز نوسان": 70, "امتیاز افت": 60,
        "امتیاز آلفا": 90, "امتیاز بتا": 80,
        "امتیاز اندازه دارایی": 70, "امتیاز ترکیب دارایی": 80,
        "امتیاز حباب": 60, "امتیاز تنوع": 70,
    }
    result = score_breakdown(pd.DataFrame([row]), 1)
    assert len(result) == 9
    assert round(result["سهم در امتیاز نهایی"].sum(), 6) == 75


def test_fund_classification_handles_gold_and_leverage():
    assert classify_fund({"name": "صندوق طلا", "category_name": "طلا"}) == "طلا"
    assert classify_fund({"name": "سهامی اهرمی نارنج", "category_name": "سهامی اهرمی"}) == "سهامی اهرمی"
    assert classify_fund({"name": "پروژه برق خورشیدی", "category_name": "صندوق پروژه"}) == "پروژه‌ای"


def test_conservative_profile_excludes_unknown_or_high_equity_mixed_funds():
    data = pd.DataFrame([
        {"id": 1, "symbol": "FIX", "name": "درآمد ثابت", "category_name": "درآمد ثابت",
         "نوع دارایی": "درآمد ثابت", "امتیاز": 90, "پوشش داده ٪": 80},
        {"id": 2, "symbol": "MIX1", "name": "مختلط پرسهام", "category_name": "مختلط",
         "نوع دارایی": "مختلط", "امتیاز": 99, "پوشش داده ٪": 80, "stock_pct": 45},
        {"id": 3, "symbol": "MIX2", "name": "مختلط نامشخص", "category_name": "مختلط",
         "نوع دارایی": "مختلط", "امتیاز": 98, "پوشش داده ٪": 80, "stock_pct": None},
        {"id": 4, "symbol": "MIX3", "name": "مختلط کم‌سهام", "category_name": "مختلط",
         "نوع دارایی": "مختلط", "امتیاز": 80, "پوشش داده ٪": 80, "stock_pct": 20},
    ])
    result, _ = make_portfolio(data, {"درآمد ثابت": 92, "مختلط": 8}, conservative=True)
    assert "MIX1" not in result["symbol"].tolist()
    assert "MIX2" not in result["symbol"].tolist()
    assert "MIX3" in result["symbol"].tolist()


def test_exclusion_report_explains_unallocated_group_capacity():
    data = sample_funds()
    data = data[data["نوع دارایی"] == "درآمد ثابت"].head(2)
    targets = {"درآمد ثابت": 92, "طلا": 8}
    result, _ = make_portfolio(data, targets, conservative=True)
    categories, _ = exclusion_report(data, result, targets, conservative=True)
    reason = categories.loc[categories["گروه دارایی"] == "درآمد ثابت", "دلیل وضعیت"].iloc[0]
    assert "ظرفیت" in reason
