"""Create and access the local SQLite database."""
import sqlite3
from pathlib import Path

DB_PATH = Path("data/iranfunds.db")
SCHEMA_PATH = Path(__file__).resolve().parents[2] / "database" / "schema.sql"


def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.execute("PRAGMA foreign_keys = ON")
    return db


def initialize():
    with connect() as db:
        db.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
