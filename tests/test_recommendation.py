import pandas as pd

from iranfunds.recommendation import classify_fund, exclusion_report, make_portfolio, score_breakdown


def sample_funds():
    rows = []
    for i, kind in enumerate(
        ["درآمد ثابت", "طلا", "نقره", "سایر کالایی", "سهامی", "مختلط"], 1
    ):
        rows.append({
            "id": i, "symbol": f"F{i}", "name": f"صندوق {i}",
            "category_name": kind, "نوع دارایی": kind,
            "امتیاز": 90 - i, "پوشش داده ٪": 70,
        })
        rows.append({
            "id": i + 10, "symbol": f"G{i}", "name": f"صندوق جایگزین {i}",
            "category_name": kind, "نوع دارایی": kind,
            "امتیاز": 60 - i, "پوشش داده ٪": 80,
        })
    rows.append({
        "id": 99, "symbol": "LOW", "name": "صندوق کم‌داده",
        "category_name": "سهامی", "نوع دارایی": "سهامی",
        "امتیاز": 99, "پوشش داده ٪": 34,
    })
    return pd.DataFrame(rows)


def test_portfolio_fills_missing_class_weight_without_exceeding_fund_cap():
    targets = {
        "درآمد ثابت": 45, "طلا": 15, "نقره": 5,
        "سایر کالایی": 5, "سهامی": 10, "مختلط": 20,
    }
    result, missing = make_portfolio(sample_funds(), targets)

    assert len(result) == 5
    assert round(result["سهم پیشنهادی ٪"].sum(), 6) == 100
    assert result["سهم پیشنهادی ٪"].max() <= 40
    assert set(missing) == {"نقره", "سایر کالایی"}


def test_portfolio_redistributes_missing_class_weight_and_excludes_low_coverage():
    targets = {"درآمد ثابت": 50, "طلا": 30, "سهامی": 20}
    data = sample_funds()
    data = data[data["نوع دارایی"].isin(["درآمد ثابت", "سهامی"])]
    result, missing = make_portfolio(data, targets)

    assert set(result["نوع دارایی"]) == {"درآمد ثابت", "سهامی"}
    assert round(result["سهم پیشنهادی ٪"].sum(), 6) == 100
    assert "طلا" in missing
    assert 99 not in result["id"].tolist()
    assert result["سهم پیشنهادی ٪"].max() <= 50


def test_score_breakdown_matches_weighted_final_score():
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


def test_portfolio_is_not_created_from_only_one_asset_class():
    data = sample_funds()
    data = data[data["نوع دارایی"] == "درآمد ثابت"]
    result, missing = make_portfolio(data, {"درآمد ثابت": 100})
    assert result.empty


def test_project_fund_is_not_mixed():
    row = {"name": "پروژه برق خورشیدی", "category_name": "صندوق پروژه"}
    assert classify_fund(row) == "پروژه‌ای"


def test_unknown_fund_is_not_guessed_as_mixed():
    row = {"name": "صندوق بدون اطلاعات", "category_name": "نامشخص",
           "stock_pct": None, "bond_pct": None, "deposit_pct": None}
    assert classify_fund(row) == "نامشخص"


def test_electricity_sector_stock_fund_is_not_project():
    row = {"name": "صندوق سهامی صنعت برق", "category_name": "صندوق سهامی بخشی"}
    assert classify_fund(row) == "سهامی"


def test_leveraged_fund_has_separate_asset_class():
    row = {
        "name": "سهامی اهرمی نارنج",
        "category_name": "در سهام-سهامی اهرمی",
    }
    assert classify_fund(row) == "سهامی اهرمی"


def test_leveraged_fund_is_not_selected_as_ordinary_equity():
    data = pd.DataFrame([
        {"id": 1, "symbol": "LEV", "name": "صندوق اهرمی",
         "category_name": "سهامی اهرمی", "نوع دارایی": "سهامی اهرمی",
         "امتیاز": 99, "پوشش داده ٪": 90},
        {"id": 2, "symbol": "FIX", "name": "درآمد ثابت",
         "category_name": "درآمد ثابت", "نوع دارایی": "درآمد ثابت",
         "امتیاز": 80, "پوشش داده ٪": 90},
        {"id": 3, "symbol": "STK", "name": "سهامی عادی",
         "category_name": "سهامی", "نوع دارایی": "سهامی",
         "امتیاز": 75, "پوشش داده ٪": 90},
    ])
    result, _ = make_portfolio(
        data, {"درآمد ثابت": 50, "سهامی": 50, "سهامی اهرمی": 0}
    )
    assert "LEV" not in result["symbol"].tolist()


def test_score_breakdown_uses_effective_return_weight():
    row = {
        "id": 2, "پوشش داده ٪": 87.5, "امتیاز": 70,
        "امتیاز بازدهی": 80, "امتیاز بازدهی وزن مؤثر": 12.5,
    }
    result = score_breakdown(pd.DataFrame([row]), 2)
    returns = result[result["معیار"] == "بازدهی چنددوره‌ای"].iloc[0]
    assert returns["وزن مؤثر خام ٪"] == 12.5
    assert round(returns["وزن معیار ٪"], 4) == round(12.5 / 87.5 * 100, 4)
    assert round(result["سهم در امتیاز نهایی"].sum(), 6) == round(
        80 * 12.5 / 87.5, 6
    )


def test_large_class_weight_splits_between_close_scoring_funds():
    data = sample_funds()
    data.loc[data["id"] == 5, "امتیاز"] = 90
    data.loc[data["id"] == 15, "امتیاز"] = 85
    data.loc[data["id"] == 2, "امتیاز"] = 89
    data.loc[data["id"] == 12, "امتیاز"] = 84
    targets = {"سهامی": 50, "طلا": 25, "مختلط": 15}
    result, missing = make_portfolio(data, targets)

    assert len(result) == 5
    assert round(result.loc[result["نوع دارایی"] == "سهامی", "سهم پیشنهادی ٪"].sum(), 6) >= 50
    assert round(result.loc[result["نوع دارایی"] == "طلا", "سهم پیشنهادی ٪"].sum(), 6) >= 25
    assert round(result["سهم پیشنهادی ٪"].sum(), 6) == 100


def test_private_fund_is_not_classified_as_fixed_income():
    row = {
        "name": "خصوصی کمان کاریزما", "category_name": "درآمد ثابت",
        "stock_pct": 0, "bond_pct": 90, "deposit_pct": 10,
    }
    assert classify_fund(row) == "خصوصی"


def test_single_candidate_cannot_break_concentration_limit():
    data = sample_funds()
    data = data[
        ((data["نوع دارایی"] == "درآمد ثابت") & (data["id"] == 1))
        | ((data["نوع دارایی"] == "طلا") & (data["id"] == 2))
    ]
    result, missing = make_portfolio(
        data, {"درآمد ثابت": 65, "طلا": 15, "سهامی": 20}, max_funds=5
    )
    assert result.empty
    assert "درآمد ثابت" in missing

# آزمون‌های کنترل ریسک و تفکیک صندوق‌های اهرمی.



def test_conservative_portfolio_redistributes_missing_weight():
    data = pd.DataFrame([
        {"id": 1, "symbol": "FIX1", "name": "درآمد ثابت یک", "category_name": "درآمد ثابت",
         "نوع دارایی": "درآمد ثابت", "امتیاز": 90, "پوشش داده ٪": 80},
        {"id": 2, "symbol": "FIX2", "name": "درآمد ثابت دو", "category_name": "درآمد ثابت",
         "نوع دارایی": "درآمد ثابت", "امتیاز": 85, "پوشش داده ٪": 80},
        {"id": 3, "symbol": "FIX3", "name": "درآمد ثابت سه", "category_name": "درآمد ثابت",
         "نوع دارایی": "درآمد ثابت", "امتیاز": 82, "پوشش داده ٪": 80},
        {"id": 4, "symbol": "GOLD", "name": "صندوق طلا", "category_name": "طلا",
         "نوع دارایی": "طلا", "امتیاز": 80, "پوشش داده ٪": 80},
    ])
    result, missing = make_portfolio(
        data, {"درآمد ثابت": 55, "طلا": 8, "سهامی": 4, "مختلط": 8},
        conservative=True, redistribute_missing=True,
    )
    assert round(result["سهم پیشنهادی ٪"].sum(), 6) == 100
    assert set(missing) == {"سهامی", "مختلط"}


def test_conservative_portfolio_rejects_risky_or_unknown_mixed_funds():
    data = pd.DataFrame([
        {"id": 1, "symbol": "FIX1", "name": "درآمد ثابت یک", "category_name": "درآمد ثابت",
         "نوع دارایی": "درآمد ثابت", "امتیاز": 90, "پوشش داده ٪": 80},
        {"id": 2, "symbol": "FIX2", "name": "درآمد ثابت دو", "category_name": "درآمد ثابت",
         "نوع دارایی": "درآمد ثابت", "امتیاز": 85, "پوشش داده ٪": 80},
        {"id": 3, "symbol": "FIX3", "name": "درآمد ثابت سه", "category_name": "درآمد ثابت",
         "نوع دارایی": "درآمد ثابت", "امتیاز": 82, "پوشش داده ٪": 80},
        {"id": 4, "symbol": "MIX1", "name": "مختلط پرسهام", "category_name": "مختلط",
         "نوع دارایی": "مختلط", "امتیاز": 99, "پوشش داده ٪": 80, "stock_pct": 45},
        {"id": 5, "symbol": "MIX2", "name": "مختلط نامشخص", "category_name": "مختلط",
         "نوع دارایی": "مختلط", "امتیاز": 98, "پوشش داده ٪": 80, "stock_pct": None},
        {"id": 6, "symbol": "MIX3", "name": "مختلط کم‌سهام", "category_name": "مختلط",
         "نوع دارایی": "مختلط", "امتیاز": 80, "پوشش داده ٪": 80, "stock_pct": 20},
    ])
    result, _ = make_portfolio(
        data, {"درآمد ثابت": 55, "مختلط": 8},
        conservative=True, redistribute_missing=True,
    )
    assert "MIX3" in result["symbol"].tolist()
    assert "MIX1" not in result["symbol"].tolist()
    assert "MIX2" not in result["symbol"].tolist()
    assert round(result["سهم پیشنهادی ٪"].sum(), 6) == 100


def test_sector_detection_uses_industry_names_without_sector_word():
    from iranfunds.recommendation import _is_sector_fund
    assert _is_sector_fund({"name": "صندوق سهامی صنعت برق", "category_name": "در سهام"})
    assert _is_sector_fund({"name": "صندوق پتروشیمی", "category_name": "در سهام"})


def test_low_score_fund_is_excluded_and_its_group_weight_is_redistributed():
    data = pd.DataFrame([
        {"id": 1, "symbol": "FIX", "name": "درآمد ثابت", "category_name": "درآمد ثابت",
         "نوع دارایی": "درآمد ثابت", "امتیاز": 80, "پوشش داده ٪": 80},
        {"id": 4, "symbol": "FIX2", "name": "درآمد ثابت دوم", "category_name": "درآمد ثابت",
         "نوع دارایی": "درآمد ثابت", "امتیاز": 78, "پوشش داده ٪": 80},
        {"id": 2, "symbol": "GOLD", "name": "طلا", "category_name": "طلا",
         "نوع دارایی": "طلا", "امتیاز": 75, "پوشش داده ٪": 80},
        {"id": 5, "symbol": "MIX", "name": "مختلط ضعیف", "category_name": "مختلط",
         "نوع دارایی": "مختلط", "امتیاز": 47, "پوشش داده ٪": 80},
    ])
    targets = {"درآمد ثابت": 40, "طلا": 40, "مختلط": 20}
    result, missing = make_portfolio(data, targets)
    assert set(result["symbol"]) == {"FIX", "FIX2", "GOLD"}
    assert round(result["سهم پیشنهادی ٪"].sum(), 6) == 100
    assert "مختلط" in missing
    _, report = exclusion_report(data, result, targets)
    reason = report.loc[report["نماد"] == "MIX", "دلیل انتخاب‌نشدن"].iloc[0]
    assert "کمتر از حداقل کیفیت 50" in reason


def test_exclusion_report_uses_same_redistribution_weights_as_portfolio_builder():
    data = pd.DataFrame([
        {"id": 1, "symbol": "FIX", "name": "درآمد ثابت", "category_name": "درآمد ثابت",
         "نوع دارایی": "درآمد ثابت", "امتیاز": 80, "پوشش داده ٪": 80},
        {"id": 3, "symbol": "FIX2", "name": "درآمد ثابت دوم", "category_name": "درآمد ثابت",
         "نوع دارایی": "درآمد ثابت", "امتیاز": 78, "پوشش داده ٪": 80},
        {"id": 2, "symbol": "GOLD", "name": "طلا", "category_name": "طلا",
         "نوع دارایی": "طلا", "امتیاز": 75, "پوشش داده ٪": 80},
    ])
    targets = {"درآمد ثابت": 40, "طلا": 40, "مختلط": 20}
    result, missing = make_portfolio(data, targets, conservative=True)
    categories, _ = exclusion_report(data, result, targets, conservative=True)
    assert round(result["سهم پیشنهادی ٪"].sum(), 6) == 100
    assert set(missing) == {"مختلط"}
    assert categories.loc[categories["گروه دارایی"] == "مختلط", "دلیل وضعیت"].iloc[0] != "این گروه وارد سبد شده است."




def test_missing_weight_uses_observed_group_risk_not_fixed_priority():
    data = pd.DataFrame([
        {"id": 1, "symbol": "FIX1", "name": "درآمد ثابت یک", "category_name": "درآمد ثابت", "نوع دارایی": "درآمد ثابت", "امتیاز": 80, "پوشش داده ٪": 80, "نوسان تاریخی": 0.001, "بیشترین افت ٪": -1},
        {"id": 2, "symbol": "FIX2", "name": "درآمد ثابت دو", "category_name": "درآمد ثابت", "نوع دارایی": "درآمد ثابت", "امتیاز": 80, "پوشش داده ٪": 80, "نوسان تاریخی": 0.001, "بیشترین افت ٪": -1},
        {"id": 3, "symbol": "GOLD", "name": "طلا", "category_name": "طلا", "نوع دارایی": "طلا", "امتیاز": 90, "پوشش داده ٪": 80, "نوسان تاریخی": 0.01, "بیشترین افت ٪": -8},
        {"id": 4, "symbol": "STOCK", "name": "سهامی", "category_name": "سهامی", "نوع دارایی": "سهامی", "امتیاز": 95, "پوشش داده ٪": 80, "نوسان تاریخی": 0.02, "بیشترین افت ٪": -20},
    ])
    targets = {"درآمد ثابت": 60, "طلا": 20, "مختلط": 20}
    result, _ = make_portfolio(data, targets, conservative=True)
    weights = result.groupby("نوع دارایی")["سهم پیشنهادی ٪"].sum()
    assert round(result["سهم پیشنهادی ٪"].sum(), 6) == 100
    assert weights["درآمد ثابت"] < 80
    assert weights["طلا"] > 20

    
def test_group_weight_is_capped_and_shared_with_other_eligible_groups():
    data = pd.DataFrame([
        {"id": 1, "symbol": "FIX1", "name": "درآمد ثابت یک", "category_name": "درآمد ثابت",
         "نوع دارایی": "درآمد ثابت", "امتیاز": 90, "پوشش داده ٪": 80,
         "نوسان تاریخی": 0.001, "بیشترین افت ٪": -1},
        {"id": 2, "symbol": "FIX2", "name": "درآمد ثابت دو", "category_name": "درآمد ثابت",
         "نوع دارایی": "درآمد ثابت", "امتیاز": 88, "پوشش داده ٪": 80,
         "نوسان تاریخی": 0.001, "بیشترین افت ٪": -1},
        {"id": 3, "symbol": "GOLD", "name": "صندوق طلا", "category_name": "طلا",
         "نوع دارایی": "طلا", "امتیاز": 85, "پوشش داده ٪": 80,
         "نوسان تاریخی": 0.01, "بیشترین افت ٪": -8},
        {"id": 4, "symbol": "STOCK", "name": "صندوق سهامی", "category_name": "سهامی",
         "نوع دارایی": "سهامی", "امتیاز": 80, "پوشش داده ٪": 80,
         "نوسان تاریخی": 0.02, "بیشترین افت ٪": -20},
    ])
    targets = {"درآمد ثابت": 95, "طلا": 3, "سهامی": 2}
    result, _ = make_portfolio(data, targets, conservative=True)
    weights = result.groupby("نوع دارایی")["سهم پیشنهادی ٪"].sum()

    assert round(result["سهم پیشنهادی ٪"].sum(), 6) == 100
    assert weights["درآمد ثابت"] <= 80
    assert len(result[result["نوع دارایی"] == "درآمد ثابت"]) <= 2

    categories, _ = exclusion_report(data, result, targets, conservative=True)
    assert categories.loc[
        categories["گروه دارایی"] == "درآمد ثابت", "منتخب"
    ].iloc[0] == 2
