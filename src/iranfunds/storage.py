"""Small SQLite cache for API responses."""
import json
import sqlite3
from pathlib import Path

DB_PATH = Path("data/iranfunds.db")


def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.execute("""CREATE TABLE IF NOT EXISTS api_cache (
        cache_key TEXT PRIMARY KEY, endpoint TEXT NOT NULL,
        saved_at TEXT DEFAULT CURRENT_TIMESTAMP, response TEXT NOT NULL
    )""")
    return db


def save_response(cache_key, endpoint, data):
    with connect() as db:
        db.execute(
            "INSERT OR REPLACE INTO api_cache (cache_key, endpoint, response) VALUES (?, ?, ?)",
            (cache_key, endpoint, json.dumps(data, ensure_ascii=False)),
        )


def get_response(cache_key):
    with connect() as db:
        row = db.execute("SELECT response FROM api_cache WHERE cache_key = ?", (cache_key,)).fetchone()
    return json.loads(row[0]) if row else None
