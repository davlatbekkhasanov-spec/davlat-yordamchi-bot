import sqlite3
import tempfile
import unittest

from hub_yunus_shuxrat_fix import SHUXRAT_FIRST_DAY, repair_yunus_shuxrat_attribution
from employee_registry import CANONICAL_YUNUS, SHUXRAT_TG_ID, YUNUS_TG_ID


class YunusShuxratFixTest(unittest.TestCase):
    def test_moves_hub_events_before_cutoff(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
            db = tmp.name
        conn = sqlite3.connect(db)
        conn.executescript(
            """
            CREATE TABLE cross_bot_events (
                id INTEGER PRIMARY KEY, day TEXT, tg_id INT, bot_key TEXT, summary TEXT, created_at TEXT);
            CREATE TABLE reports (
                id INTEGER PRIMARY KEY, day TEXT, period TEXT, tg_id INT, employee TEXT,
                category TEXT, value INT, created_at TEXT);
            CREATE TABLE employee_links (tg_id INT PRIMARY KEY, employee TEXT);
            CREATE TABLE hub_seed_meta (key TEXT PRIMARY KEY, value TEXT);
            """
        )
        conn.execute(
            "INSERT INTO cross_bot_events(day,tg_id,bot_key,summary,created_at) VALUES (?,?,?,?,?)",
            ("2026-12-01", SHUXRAT_TG_ID, "ombor", "x", "t"),
        )
        conn.execute(
            "INSERT INTO cross_bot_events(day,tg_id,bot_key,summary,created_at) VALUES (?,?,?,?,?)",
            (SHUXRAT_FIRST_DAY, SHUXRAT_TG_ID, "ombor", "y", "t"),
        )
        conn.execute(
            "INSERT INTO reports(day,period,tg_id,employee,category,value,created_at) VALUES (?,?,?,?,?,?,?)",
            ("2026-12-01", "day", SHUXRAT_TG_ID, CANONICAL_YUNUS, "cat", 10, "t"),
        )
        conn.commit()
        conn.close()

        res = repair_yunus_shuxrat_attribution(db, apply=True)
        self.assertEqual(res["moved"]["cross_bot_events"], 1)
        conn = sqlite3.connect(db)
        self.assertEqual(
            conn.execute("SELECT COUNT(*) FROM cross_bot_events WHERE tg_id=?", (YUNUS_TG_ID,)).fetchone()[0],
            1,
        )
        self.assertEqual(
            conn.execute("SELECT COUNT(*) FROM cross_bot_events WHERE tg_id=? AND day=?", (SHUXRAT_TG_ID, SHUXRAT_FIRST_DAY)).fetchone()[0],
            1,
        )
        self.assertEqual(
            conn.execute("SELECT tg_id FROM reports LIMIT 1").fetchone()[0],
            YUNUS_TG_ID,
        )
        conn.close()


if __name__ == "__main__":
    unittest.main()