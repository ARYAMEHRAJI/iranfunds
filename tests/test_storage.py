from iranfunds.storage import get_response, save_response


def test_save_and_read_response(tmp_path, monkeypatch):
    import iranfunds.storage as storage
    monkeypatch.setattr(storage, "DB_PATH", tmp_path / "test.db")
    save_response("funds", "/api/v2/funds", {"items": [1, 2]})
    assert get_response("funds") == {"items": [1, 2]}
