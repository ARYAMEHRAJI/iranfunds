import pandas as pd

from iranfunds.recommendation import make_portfolio, score_breakdown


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


def test_portfolio_keeps_four_main_classes_and_avoids_tiny_weights():
    targets = {
        "درآمد ثابت": 45, "طلا": 15, "نقره": 5,
        "سایر کالایی": 5, "سهامی": 10, "مختلط": 20,
    }
    result, missing = make_portfolio(sample_funds(), targets)

    assert len(result) == 4
    assert result["نوع دارایی"].nunique() == 4
    assert set(result["id"].tolist()) == {1, 2, 5, 6}
    assert round(result["سهم پیشنهادی ٪"].sum(), 6) == 85
    assert result["سهم پیشنهادی ٪"].min() >= 10
    assert set(missing) == {"نقره", "سایر کالایی"}


def test_portfolio_keeps_missing_class_weight_unallocated_and_excludes_low_coverage():
    targets = {"درآمد ثابت": 50, "طلا": 30, "سهامی": 20}
    data = sample_funds()
    data = data[data["نوع دارایی"].isin(["درآمد ثابت", "سهامی"])]
    result, missing = make_portfolio(data, targets)

    assert set(result["نوع دارایی"]) == {"درآمد ثابت", "سهامی"}
    assert round(result["سهم پیشنهادی ٪"].sum(), 6) == 60
    assert "طلا" in missing
    assert 99 not in result["id"].tolist()
    assert result["سهم پیشنهادی ٪"].min() >= 20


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
    from iranfunds.recommendation import classify_fund
    row = {"name": "پروژه برق خورشیدی", "category_name": "صندوق پروژه"}
    assert classify_fund(row) == "پروژه‌ای"


def test_unknown_fund_is_not_guessed_as_mixed():
    from iranfunds.recommendation import classify_fund
    row = {"name": "صندوق بدون اطلاعات", "category_name": "نامشخص",
           "stock_pct": None, "bond_pct": None, "deposit_pct": None}
    assert classify_fund(row) == "نامشخص"

def test_electricity_sector_stock_fund_is_not_project():
    from iranfunds.recommendation import classify_fund
    row = {"name": "صندوق سهامی صنعت برق", "category_name": "صندوق سهامی بخشی"}
    assert classify_fund(row) == "سهامی"

def test_score_breakdown_uses_effective_return_weight():
    row = {
        "id": 2, "پوشش داده ٪": 87.5, "امتیاز": 70,
        "امتیاز بازدهی": 80, "امتیاز بازدهی وزن مؤثر": 12.5,
    }
    result = score_breakdown(pd.DataFrame([row]), 2)
    returns = result[result["معیار"] == "بازدهی چنددوره‌ای"].iloc[0]

    assert returns["وزن معیار ٪"] == 12.5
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
    assert round(result.loc[result["نوع دارایی"] == "سهامی", "سهم پیشنهادی ٪"].sum(), 6) == 50
    assert round(result.loc[result["نوع دارایی"] == "طلا", "سهم پیشنهادی ٪"].sum(), 6) == 25
    assert round(result["سهم پیشنهادی ٪"].sum(), 6) == 90


def test_private_fund_is_not_classified_as_fixed_income():
    from iranfunds.recommendation import classify_fund
    row = {
        "name": "خصوصی کمان کاریزما",
        "category_name": "درآمد ثابت",
        "stock_pct": 0,
        "bond_pct": 90,
        "deposit_pct": 10,
    }
    assert classify_fund(row) == "خصوصی"


def test_single_fund_in_large_class_is_capped_at_40_percent():
    data = sample_funds()
    data = data[
        ((data["نوع دارایی"] == "درآمد ثابت") & (data["id"] == 1))
        | ((data["نوع دارایی"] == "طلا") & (data["id"] == 2))
    ]
    result, missing = make_portfolio(
        data,
        {"درآمد ثابت": 65, "طلا": 15, "سهامی": 20},
        max_funds=5,
    )
    assert len(result) == 2
    fixed = result[result["نوع دارایی"] == "درآمد ثابت"].iloc[0]
    assert fixed["سهم پیشنهادی ٪"] == 40
