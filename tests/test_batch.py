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
