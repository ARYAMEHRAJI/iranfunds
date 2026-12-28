import pandas as pd

from iranfunds.recommendation import classify_fund, fund_strategy, fund_peer_group, exclusion_report, make_portfolio, score_breakdown, portfolio_targets, peer_percentile, fund_alternatives, portfolio_overlap, final_fund_score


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


def test_portfolio_fully_allocates_all_four_asset_groups():
    data = sample_funds()
    targets = {"درآمد ثابت": 35, "طلا": 40, "سهامی": 15, "نقره": 6, "سایر کالایی": 4}
    result, _ = make_portfolio(data, targets, conservative=True)
    assert round(result["سهم پیشنهادی ٪"].sum(), 6) == 100
    assert result["سهم پیشنهادی ٪"].max() <= 40
    assert set(result["نوع دارایی"]).issubset(set(targets))


def test_missing_asset_group_is_redistributed_without_cash():
    data = sample_funds()
    data = data[data["نوع دارایی"] != "طلا"]
    targets = {"درآمد ثابت": 35, "طلا": 40, "سهامی": 15, "نقره": 6, "سایر کالایی": 4}
    result, missing = make_portfolio(data, targets)
    assert "طلا" in missing
    assert round(result["سهم پیشنهادی ٪"].sum(), 6) == 100
    assert result["سهم پیشنهادی ٪"].max() <= 40


def test_mixed_funds_can_be_selected_without_asset_decomposition():
    data = sample_funds()
    targets = {"درآمد ثابت": 30, "طلا": 30, "سهامی": 15, "مختلط": 5, "نقره": 20}
    result, _ = make_portfolio(data, targets)
    assert "مختلط" in result["نوع دارایی"].tolist()


def test_portfolio_has_no_fixed_fund_count_limit():
    data = pd.DataFrame([
        {"id": 1, "symbol": "FIX", "name": "درآمد ثابت", "نوع دارایی": "درآمد ثابت", "سبک صندوق": "درآمد ثابت", "امتیاز": 90, "پوشش داده ٪": 80},
        {"id": 2, "symbol": "GOLD", "name": "طلا", "نوع دارایی": "طلا", "سبک صندوق": "طلا", "امتیاز": 90, "پوشش داده ٪": 80},
        {"id": 3, "symbol": "SIL", "name": "نقره", "نوع دارایی": "نقره", "سبک صندوق": "نقره", "امتیاز": 90, "پوشش داده ٪": 80},
        {"id": 4, "symbol": "EQ", "name": "سهامی", "نوع دارایی": "سهامی", "سبک صندوق": "سهامی متنوع", "امتیاز": 90, "پوشش داده ٪": 80},
        {"id": 5, "symbol": "IDX", "name": "شاخصی", "نوع دارایی": "شاخصی", "سبک صندوق": "شاخصی", "امتیاز": 90, "پوشش داده ٪": 80},
        {"id": 6, "symbol": "SEC", "name": "بخشی", "نوع دارایی": "بخشی", "سبک صندوق": "بخشی", "امتیاز": 90, "پوشش داده ٪": 80},
    ])
    targets = {"درآمد ثابت": 17, "طلا": 17, "نقره": 17, "سهامی": 17, "شاخصی": 16, "بخشی": 16}
    result, _ = make_portfolio(data, targets)
    assert len(result) == 6
    assert round(result["سهم پیشنهادی ٪"].sum(), 6) == 100

def test_score_breakdown_matches_final_score():
    row = {
        "id": 1, "پوشش داده ٪": 100, "امتیاز": 78,
        "امتیاز بازدهی": 80, "امتیاز آلفا": 90, "امتیاز بتا": 80,
        "امتیاز اندازه دارایی": 70, "امتیاز ترکیب دارایی": 80,
        "امتیاز حباب": 60, "امتیاز تنوع": 70,
    }
    result = score_breakdown(pd.DataFrame([row]), 1)
    assert len(result) == 7
    assert round(result["سهم در امتیاز نهایی"].sum(), 6) == 78


def test_fund_classification_handles_gold_and_leverage():
    assert classify_fund({"name": "صندوق طلا", "category_name": "طلا"}) == "طلا"
    assert classify_fund({"name": "سهامی اهرمی نارنج", "category_name": "سهامی اهرمی"}) == "سهامی اهرمی"
    assert classify_fund({"name": "پروژه برق خورشیدی", "category_name": "صندوق پروژه"}) == "پروژه‌ای"


def test_mixed_funds_without_asset_data_are_eligible_and_reported():
    data = pd.DataFrame([
        {"id": 1, "symbol": "FIX1", "name": "درآمد ثابت یک", "category_name": "درآمد ثابت", "نوع دارایی": "درآمد ثابت", "امتیاز": 90, "پوشش داده ٪": 80},
        {"id": 2, "symbol": "FIX2", "name": "درآمد ثابت دو", "category_name": "درآمد ثابت", "نوع دارایی": "درآمد ثابت", "امتیاز": 85, "پوشش داده ٪": 80},
        {"id": 3, "symbol": "FIX3", "name": "درآمد ثابت سه", "category_name": "درآمد ثابت", "نوع دارایی": "درآمد ثابت", "امتیاز": 80, "پوشش داده ٪": 80},
        {"id": 4, "symbol": "MIX", "name": "مختلط", "category_name": "مختلط", "نوع دارایی": "مختلط", "امتیاز": 99, "پوشش داده ٪": 80},
    ])
    targets = {"درآمد ثابت": 90, "مختلط": 10}
    result, _ = make_portfolio(data, targets)
    assert "مختلط" in result["نوع دارایی"].tolist()
    categories, _ = exclusion_report(data, result, targets)
    mixed = categories[categories["گروه دارایی"] == "مختلط"].iloc[0]
    assert mixed["واجد شرایط"] == 1

def test_exclusion_report_explains_unallocated_group_capacity():
    data = sample_funds()
    data = data[data["نوع دارایی"] == "درآمد ثابت"].head(2)
    targets = {"درآمد ثابت": 92, "طلا": 8}
    result, _ = make_portfolio(data, targets, conservative=True)
    categories, _ = exclusion_report(data, result, targets, conservative=True)
    reason = categories.loc[categories["گروه دارایی"] == "درآمد ثابت", "دلیل وضعیت"].iloc[0]
    assert "ظرفیت" in reason


def test_index_and_sector_funds_are_equity_strategies():
    assert classify_fund({"name": "صندوق شاخصی", "category_name": "شاخصی"}) == "شاخصی"
    assert fund_strategy({"name": "صندوق شاخصی", "category_name": "شاخصی"}) == "شاخصی"
    assert classify_fund({"name": "صندوق بخشی فلزات", "category_name": "بخشی"}) == "بخشی"
    assert fund_strategy({"name": "صندوق بخشی فلزات", "category_name": "بخشی"}) == "بخشی"


def test_leveraged_funds_require_aggressive_experienced_long_horizon():
    data = pd.DataFrame([
        {"id": 1, "symbol": "EQ", "name": "سهامی متنوع", "category_name": "سهامی", "نوع دارایی": "سهامی", "سبک صندوق": "سهامی متنوع", "امتیاز": 90, "پوشش داده ٪": 80},
        {"id": 2, "symbol": "LEV", "name": "سهامی اهرمی", "category_name": "سهامی اهرمی", "نوع دارایی": "سهامی", "سبک صندوق": "اهرمـی", "امتیاز": 99, "پوشش داده ٪": 80},
        {"id": 3, "symbol": "FIX", "name": "درآمد ثابت", "category_name": "درآمد ثابت", "نوع دارایی": "درآمد ثابت", "سبک صندوق": "درآمد ثابت", "امتیاز": 90, "پوشش داده ٪": 80},
        {"id": 4, "symbol": "GOLD", "name": "طلا", "category_name": "طلا", "نوع دارایی": "طلا", "سبک صندوق": "طلا", "امتیاز": 90, "پوشش داده ٪": 80},
        {"id": 5, "symbol": "SIL", "name": "نقره", "category_name": "نقره", "نوع دارایی": "نقره", "سبک صندوق": "نقره", "امتیاز": 90, "پوشش داده ٪": 80},
        {"id": 6, "symbol": "COM", "name": "کالایی", "category_name": "سایر کالایی", "نوع دارایی": "سایر کالایی", "سبک صندوق": "سایر کالایی", "امتیاز": 90, "پوشش داده ٪": 80},
    ])
    targets = {"درآمد ثابت": 10, "طلا": 30, "سهامی": 40, "نقره": 12, "سایر کالایی": 8}
    ordinary, _ = make_portfolio(data, targets, risk_level="رشدگرا", experienced=True, horizon="بیش از ۳ سال")
    assert "LEV" not in ordinary["symbol"].tolist()
    aggressive, _ = make_portfolio(data, targets, risk_level="ریسک‌پذیر", experienced=True, horizon="بیش از ۳ سال")
    if "LEV" in aggressive["symbol"].tolist():
        assert aggressive.loc[aggressive["symbol"] == "LEV", "سهم پیشنهادی ٪"].iloc[0] <= 10


def test_sector_fund_weight_is_limited_and_one_sector_is_selected():
    data = pd.DataFrame([
        {"id": 1, "symbol": "SEC1", "name": "بخشی فلزات", "category_name": "بخشی", "نوع دارایی": "سهامی", "سبک صندوق": "بخشی", "امتیاز": 99, "پوشش داده ٪": 80},
        {"id": 2, "symbol": "SEC2", "name": "بخشی بانکی", "category_name": "بخشی", "نوع دارایی": "سهامی", "سبک صندوق": "بخشی", "امتیاز": 98, "پوشش داده ٪": 80},
        {"id": 3, "symbol": "EQ1", "name": "سهامی متنوع یک", "category_name": "سهامی", "نوع دارایی": "سهامی", "سبک صندوق": "سهامی متنوع", "امتیاز": 90, "پوشش داده ٪": 80},
        {"id": 4, "symbol": "EQ2", "name": "سهامی متنوع دو", "category_name": "سهامی", "نوع دارایی": "سهامی", "سبک صندوق": "سهامی متنوع", "امتیاز": 85, "پوشش داده ٪": 80},
        {"id": 5, "symbol": "FIX", "name": "درآمد ثابت", "category_name": "درآمد ثابت", "نوع دارایی": "درآمد ثابت", "سبک صندوق": "درآمد ثابت", "امتیاز": 90, "پوشش داده ٪": 80},
        {"id": 6, "symbol": "GOLD", "name": "طلا", "category_name": "طلا", "نوع دارایی": "طلا", "سبک صندوق": "طلا", "امتیاز": 90, "پوشش داده ٪": 80},
        {"id": 7, "symbol": "SIL", "name": "نقره", "category_name": "نقره", "نوع دارایی": "نقره", "سبک صندوق": "نقره", "امتیاز": 90, "پوشش داده ٪": 80},
        {"id": 8, "symbol": "COM", "name": "کالایی", "category_name": "سایر کالایی", "نوع دارایی": "سایر کالایی", "سبک صندوق": "سایر کالایی", "امتیاز": 90, "پوشش داده ٪": 80},
    ])
    targets = {"درآمد ثابت": 10, "طلا": 30, "سهامی": 40, "نقره": 12, "سایر کالایی": 8}
    result, _ = make_portfolio(data, targets, risk_level="رشدگرا", experienced=True, horizon="بیش از ۳ سال")
    sectors = result[result["سبک صندوق"] == "بخشی"]
    assert len(sectors) <= 1
    assert sectors["سهم پیشنهادی ٪"].sum() <= 15


def test_unknown_category_is_not_guessed_as_equity():
    item = {"name": "صندوق ناشناخته", "category_name": None}
    assert fund_strategy(item) == "نامشخص"
    assert classify_fund(item) == "نامشخص"


def test_special_fund_categories_are_classified_without_guessing():
    assert classify_fund({"name": "صندوق جسورانه", "category_name": "جسورانه"}) == "جسورانه"
    assert classify_fund({"name": "صندوق در صندوق", "category_name": "صندوق در صندوق"}) == "صندوق در صندوق"
    assert classify_fund({"name": "صندوق تضمین اصل سرمایه", "category_name": "با تضمین اصل مبلغ سرمایه گذاری"}) == "تضمین اصل سرمایه"
    assert classify_fund({"name": "صندوق کالایی", "category_name": "در اوراق بهادار مبتنی بر سپرده کالایی"}) == "سایر کالایی"
    assert classify_fund({"name": "صندوق شاخصی درآمد ثابت", "category_name": "شاخصی درآمد ثابت"}) == "درآمد ثابت"
    assert classify_fund({"name": "صندوق زمین و ساختمان", "category_name": "زمین و ساختمان"}) == "املاک و مستغلات"


def test_risk_basket_targets_match_approved_allocations():
    expected = {
        "محافظه‌کار": {"درآمد ثابت": 35, "طلا": 40, "سهامی": 15, "مختلط": 5, "شاخصی": 5},
        "متوسط": {"درآمد ثابت": 25, "طلا": 35, "سهامی": 25, "مختلط": 5, "بخشی": 5, "شاخصی": 5},
        "رشدگرا": {"درآمد ثابت": 15, "طلا": 35, "نقره": 3, "سهامی": 30, "مختلط": 5, "بخشی": 6, "شاخصی": 6},
        "ریسک‌پذیر": {"درآمد ثابت": 10, "طلا": 30, "نقره": 5, "سهامی": 25, "بخشی": 10, "شاخصی": 10, "سهامی اهرمی": 10},
    }
    for risk, targets in expected.items():
        assert portfolio_targets(risk, False, None) == targets
        assert sum(targets.values()) == 100


def test_funds_are_compared_with_similar_strategies_and_sectors():
    assert fund_peer_group({"name": "صندوق شاخصی", "category_name": "در سهام-شاخصی"}) == "سهامی شاخصی"
    assert fund_peer_group({"name": "صندوق اهرمی", "category_name": "در سهام-سهامی اهرمی"}) == "سهامی اهرمـی"
    assert fund_peer_group({"name": "صندوق بخشی فلزات اساسی", "category_name": "در سهام-بخشی"}) == "سهامی بخشی فلزات"
    assert fund_peer_group({"name": "صندوق بخشی بانکی", "category_name": "در سهام-بخشی"}) == "سهامی بخشی بانکی"


def test_official_sector_category_overrides_commodity_words_in_fund_name():
    item = {"name": "نفتو داریوش", "category_name": "در سهام-بخشی"}
    assert fund_strategy(item) == "بخشی"
    assert classify_fund(item) == "بخشی"
    assert fund_peer_group(item) == "سهامی بخشی نفت و گاز"

def test_all_risk_levels_obey_category_and_strategy_restrictions():
    rows = []
    kinds = [
        ("درآمد ثابت", "درآمد ثابت", "درآمد ثابت"),
        ("طلا", "طلا", "طلا"),
        ("نقره", "نقره", "نقره"),
        ("سهامی", "سهامی متنوع", "سهامی"),
        ("مختلط", "مختلط", "مختلط"),
        ("بخشی", "بخشی", "بخشی"),
        ("شاخصی", "شاخصی", "شاخصی"),
        ("سهامی اهرمی", "اهرمـی", "سهامی اهرمی"),
    ]
    for i, (kind, style, category) in enumerate(kinds, 1):
        rows.append({
            "id": i, "symbol": f"F{i}", "name": f"صندوق {i}",
            "category_name": category, "نوع دارایی": kind, "سبک صندوق": style,
            "امتیاز": 95 - i, "پوشش داده ٪": 90,
            "stock_pct": 70, "bond_pct": 20, "deposit_pct": 5,
        })
    blocked = [
        "خصوصی", "پروژه‌ای", "بازارگردانی", "املاک و مستغلات",
        "جسورانه", "صندوق در صندوق", "تضمین اصل سرمایه", "سایر کالایی",
        "بازنشستگی",
    ]
    for i, style in enumerate(blocked, 20):
        rows.append({
            "id": i, "symbol": f"X{i}", "name": f"صندوق ممنوع {i}",
            "category_name": style, "نوع دارایی": style, "سبک صندوق": style,
            "امتیاز": 100, "پوشش داده ٪": 100,
            "stock_pct": 90, "bond_pct": 5, "deposit_pct": 5,
        })

    data = pd.DataFrame(rows)
    targets = {
        "محافظه‌کار": {"درآمد ثابت": 35, "طلا": 40, "سهامی": 15, "مختلط": 5, "شاخصی": 5},
        "متوسط": {"درآمد ثابت": 25, "طلا": 35, "سهامی": 25, "مختلط": 5, "بخشی": 5, "شاخصی": 5},
        "رشدگرا": {"درآمد ثابت": 15, "طلا": 35, "نقره": 3, "سهامی": 30, "مختلط": 5, "بخشی": 6, "شاخصی": 6},
        "ریسک‌پذیر": {"درآمد ثابت": 10, "طلا": 30, "نقره": 5, "سهامی": 25, "بخشی": 10, "شاخصی": 10, "سهامی اهرمی": 10},
    }

    for risk, weights in targets.items():
        result, _ = make_portfolio(
            data, weights, risk_level=risk, experienced=True,
            horizon="بیش از ۳ سال",
            exclude_sector=(risk == "محافظه‌کار"),
            conservative=(risk == "محافظه‌کار"),
        )
        assert round(result["سهم پیشنهادی ٪"].sum(), 6) == 100
        assert result["سهم پیشنهادی ٪"].max() <= 40
        assert not result["سبک صندوق"].isin(blocked).any()
        assert ("نقره" in result["نوع دارایی"].values) == (risk in ["رشدگرا", "ریسک‌پذیر"])
        assert ("مختلط" in result["نوع دارایی"].values) == (risk != "ریسک‌پذیر")
        assert result.loc[result["سبک صندوق"] == "بخشی", "سهم پیشنهادی ٪"].sum() <= 15
        if risk == "محافظه‌کار":
            assert "بخشی" not in result["سبک صندوق"].values
        if risk != "ریسک‌پذیر":
            assert "اهرمـی" not in result["سبک صندوق"].values
        else:
            assert result.loc[result["سبک صندوق"] == "اهرمـی", "سهم پیشنهادی ٪"].sum() <= 10


def test_leverage_is_removed_when_user_is_not_experienced_or_horizon_is_short():
    data = pd.DataFrame([
        {"id": 1, "symbol": "LEV", "name": "اهرم", "category_name": "سهامی اهرمی",
         "نوع دارایی": "سهامی اهرمی", "سبک صندوق": "اهرمـی", "امتیاز": 99,
         "پوشش داده ٪": 100},
        {"id": 2, "symbol": "FIX", "name": "درآمد ثابت", "category_name": "درآمد ثابت",
         "نوع دارایی": "درآمد ثابت", "سبک صندوق": "درآمد ثابت", "امتیاز": 90,
         "پوشش داده ٪": 100},
        {"id": 3, "symbol": "GOLD", "name": "طلا", "category_name": "طلا",
         "نوع دارایی": "طلا", "سبک صندوق": "طلا", "امتیاز": 90,
         "پوشش داده ٪": 100},
        {"id": 4, "symbol": "EQ", "name": "سهامی", "category_name": "سهامی",
         "نوع دارایی": "سهامی", "سبک صندوق": "سهامی متنوع", "امتیاز": 90,
         "پوشش داده ٪": 100},
    ])
    targets = {"درآمد ثابت": 10, "طلا": 30, "سهامی": 50, "سهامی اهرمی": 10}
    for experienced, horizon in [(False, "بیش از ۳ سال"), (True, "کمتر از یک سال")]:
        result, _ = make_portfolio(
            data, targets, risk_level="ریسک‌پذیر",
            experienced=experienced, horizon=horizon,
        )
        assert "LEV" not in result["symbol"].tolist()
        assert round(result["سهم پیشنهادی ٪"].sum(), 6) == 100


def test_single_fund_peer_group_gets_neutral_not_perfect_percentile():
    result = peer_percentile(pd.Series([12.0]), pd.Series(["سهامی بخشی سایر"]))
    assert result.iloc[0] == 50


def test_multiple_peer_funds_keep_relative_percentile_ranking():
    result = peer_percentile(pd.Series([10.0, 20.0]), pd.Series(["سهامی", "سهامی"]))
    assert result.tolist() == [50.0, 100.0]


def test_fund_alternatives_show_next_eligible_funds_and_score_gap():
    data = pd.DataFrame([
        {"id": 1, "symbol": "EQ1", "name": "سهامی اول", "نوع دارایی": "سهامی",
         "سبک صندوق": "سهامی متنوع", "امتیاز": 90, "پوشش داده ٪": 90},
        {"id": 2, "symbol": "EQ2", "name": "سهامی دوم", "نوع دارایی": "سهامی",
         "سبک صندوق": "سهامی متنوع", "امتیاز": 85, "پوشش داده ٪": 80},
        {"id": 3, "symbol": "EQ3", "name": "سهامی سوم", "نوع دارایی": "سهامی",
         "سبک صندوق": "سهامی متنوع", "امتیاز": 80, "پوشش داده ٪": 75},
    ])
    portfolio = pd.DataFrame([{
        "id": 1, "symbol": "EQ1", "name": "سهامی اول",
        "نوع دارایی": "سهامی", "امتیاز": 90, "سهم پیشنهادی ٪": 100,
    }])
    result = fund_alternatives(
        data, portfolio, {"سهامی": 100}, risk_level="رشدگرا",
        experienced=True, horizon="بیش از ۳ سال",
    )
    assert result["symbol"].tolist() == ["EQ2", "EQ3"]
    assert result["اختلاف با منتخب"].tolist() == [-5, -10]


def test_portfolio_overlap_calculates_shared_assets_and_total_exposure():
    holdings = pd.DataFrame([
        {"fund_id": 1, "report_date": "2026-12-01", "holding": "شرکت الف",
         "holding_symbol": "AAA", "holding_investats_id": "A", "weight": 0.5},
        {"fund_id": 1, "report_date": "2026-12-01", "holding": "شرکت ب",
         "holding_symbol": "BBB", "holding_investats_id": "B", "weight": 0.5},
        {"fund_id": 2, "report_date": "2026-12-05", "holding": "شرکت الف",
         "holding_symbol": "AAA", "holding_investats_id": "A", "weight": 0.3},
        {"fund_id": 2, "report_date": "2026-12-05", "holding": "شرکت ج",
         "holding_symbol": "CCC", "holding_investats_id": "C", "weight": 0.7},
    ])
    portfolio = pd.DataFrame([
        {"id": 1, "symbol": "F1", "name": "صندوق اول", "سهم پیشنهادی ٪": 60},
        {"id": 2, "symbol": "F2", "name": "صندوق دوم", "سهم پیشنهادی ٪": 40},
    ])
    pairs, exposures, coverage = portfolio_overlap(holdings, portfolio)
    assert round(pairs.iloc[0]["وزن مشترک در دو پرتفوی ٪"], 2) == 30
    shared = exposures.loc[exposures["نام دارایی"] == "AAA", "سهم از کل سبد ٪"].iloc[0]
    assert round(shared, 2) == 42
    assert coverage["تعداد دارایی"].tolist() == [2, 2]


def test_final_score_matches_sum_of_displayed_score_breakdown():
    row = {
        "id": 1, "پوشش داده ٪": 100, "امتیاز": 78,
        "امتیاز بازدهی": 80, "امتیاز آلفا": 90, "امتیاز بتا": 80,
        "امتیاز اندازه دارایی": 70, "امتیاز ترکیب دارایی": 80,
        "امتیاز حباب": 60, "امتیاز تنوع": 70,
    }
    data = pd.DataFrame([row])
    assert round(final_fund_score(data, 1), 6) == 78
