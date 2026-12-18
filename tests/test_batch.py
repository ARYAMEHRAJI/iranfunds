from iranfunds.batch import build_sync_commands


def test_batch_plan_contains_all_selected_sync_steps():
    commands = build_sync_commands("2026-01-01", "2026-01-31")
    assert len(commands) == 23
    assert commands[0][0] == "scripts/sync_reference_data.py"
    assert commands[1][2] == "profiles"
    assert commands[-1][2] == "cash_flow_live"


def test_batch_plan_uses_requested_dates_and_page_size():
    commands = build_sync_commands("2026-02-01", "2026-02-28", page_size=50)
    assert "--start-date" in commands[2]
    assert commands[2][commands[2].index("--start-date") + 1] == "2026-02-01"
    assert "--page-size" in commands[0]
    assert commands[0][commands[0].index("--page-size") + 1] == "50"



def test_sync_dates_accept_valid_range():
    from iranfunds.batch import validate_sync_dates
    validate_sync_dates("2026-01-01", "2026-01-31")


def test_sync_dates_reject_invalid_calendar_date():
    import pytest
    from iranfunds.batch import validate_sync_dates
    with pytest.raises(ValueError, match="معتبر"):
        validate_sync_dates("2026-02-30", "2026-03-01")


def test_sync_dates_reject_reversed_range():
    import pytest
    from iranfunds.batch import validate_sync_dates
    with pytest.raises(ValueError, match="شروع"):
        validate_sync_dates("2026-02-01", "2026-01-31")
