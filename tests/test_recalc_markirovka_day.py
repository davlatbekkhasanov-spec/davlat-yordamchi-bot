import os
import sqlite3
import tempfile

from tools.recalc_markirovka_day import recalc


def _seed_orphan(db: str, day: str) -> None:
    con = sqlite3.connect(db)
    con.execute(
        """
        CREATE TABLE reports (
            id INTEGER PRIMARY KEY, day TEXT, period TEXT, tg_id INTEGER,
            employee TEXT, category TEXT, value INTEGER, created_at TEXT
        )
        """
    )
    con.execute(
        """
        CREATE TABLE cross_bot_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT, tg_id INTEGER,
            bot_key TEXT, summary TEXT, created_at TEXT
        )
        """
    )
    # Eski 1:1 ball, hub event yo'q
    con.execute(
        "INSERT INTO reports VALUES (1,?,?,?,?,?,?,?)",
        (day, "2026-12", 0, "Test User", "Маркеровка", 10, "t"),
    )
    con.commit()
    con.close()


def test_recalc_orphan_reports_1_to_1_to_five_rule():
    day = "2026-12-12"
    with tempfile.TemporaryDirectory() as tmp:
        db = os.path.join(tmp, "data.db")
        _seed_orphan(db, day)
        out = recalc(db, day, apply=True)
        assert out["after"].get("Test User") == 2
        assert out["records_changed"] == 1