from iranfunds.planner import estimate_requests


def test_request_estimate_for_empty_database():
    items, total = estimate_requests(0, 0)
    assert items["اطلاعات پایه"] == 2
    assert items["جریان نقدینگی"] == 0
    assert total == 18


def test_request_estimate_uses_batches_and_page_limit():
    items, total = estimate_requests(51, 50, max_pages=2)
    assert items["اطلاعات پایه"] == 8
    assert items["متادیتا، بازدهی و بازدهی زنده"] == 12
    assert items["پرتفوی و گردش پرتفوی"] == 8
    assert items["جریان نقدینگی"] == 2
    assert total == 62
