#!/usr/bin/env python3
"""One-off audit/fix Yunus vs Shuxrat attribution on hub DB."""
from __future__ import annotations

import sqlite3
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

YUNUS = 6991673998
SHUX = 2053863653
SHUXRAT_FIRST_DAY = "2026-12-08"  # account creation / roster split

DB = sys.argv[1] if len(sys.argv) > 1 else "/data/data.db"
APPLY = "--apply" in sys.argv


def main() -> None:
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row

    print("DB:", DB)
    print("\n=== employee_links ===")
    for r in conn.execute(
        """SELECT tg_id, employee FROM employee_links
           WHERE tg_id IN (?, ?) OR employee LIKE '%Yunus%' OR employee LIKE '%Shuxrat%'""",
        (YUNUS, SHUX),
    ):
        print(dict(r))

    print("\n=== cross_bot_events counts (all time) ===")
    for tg in (YUNUS, SHUX):
        c = conn.execute("SELECT COUNT(*) FROM cross_bot_events WHERE tg_id=?", (tg,)).fetchone()[0]
        dec = conn.execute(
            "SELECT COUNT(*) FROM cross_bot_events WHERE tg_id=? AND day LIKE '2026-12%'", (tg,)
        ).fetchone()[0]
        print(f"  tg {tg}: total={c} dec={dec}")

    mis = conn.execute(
        "SELECT COUNT(*) FROM cross_bot_events WHERE tg_id=? AND day < ?",
        (SHUX, SHUXRAT_FIRST_DAY),
    ).fetchone()[0]
    print(f"\nShuxrat events before {SHUXRAT_FIRST_DAY}: {mis}")

    print("\n=== reports (metrics) Yunus/Shuxrat Dec 2026 ===")
    for r in conn.execute(
        """SELECT employee, COUNT(*) c FROM reports
           WHERE day LIKE '2026-12%' AND (employee LIKE '%Yunus%' OR employee LIKE '%Shuxrat%')
           GROUP BY employee"""
    ):
        print(dict(r))

    wrong_rep = conn.execute(
        """SELECT COUNT(*) FROM reports
           WHERE employee LIKE '%Shuxrat%' AND day < ?""",
        (SHUXRAT_FIRST_DAY,),
    ).fetchone()[0]
    print(f"Shuxrat-named reports before {SHUXRAT_FIRST_DAY}: {wrong_rep}")

    from analytics_queries import period_ranking  # noqa: E402

    import os

    os.environ.setdefault("DB_PATH", DB)
    # reload path for analytics
    import cross_bot_hub as ch

    ch.DB_PATH = DB

    ref = date(2026, 12, 8)
    rows = period_ranking("month", ref)
    print("\n=== period_ranking month ref 2026-12-08 top 5 ===")
    for i, row in enumerate(rows[:5], 1):
        print(i, row.get("employee"), row.get("points"), row.get("tg_id"))

    if APPLY:
        cur = conn.cursor()
        n_ce = cur.execute(
            "UPDATE cross_bot_events SET tg_id=? WHERE tg_id=? AND day < ?",
            (YUNUS, SHUX, SHUXRAT_FIRST_DAY),
        ).rowcount
        n_rep = cur.execute(
            """UPDATE reports SET employee='Sagdullaev Yunus'
               WHERE employee LIKE '%Shuxrat%' AND day < ?""",
            (SHUXRAT_FIRST_DAY,),
        ).rowcount
        # reports might use tg? check schema
        cur.execute(
            "INSERT OR REPLACE INTO employee_links(tg_id, employee) VALUES (?, ?)",
            (YUNUS, "Sagdullaev Yunus"),
        )
        cur.execute(
            "INSERT OR REPLACE INTO employee_links(tg_id, employee) VALUES (?, ?)",
            (SHUX, "Shodiboev Shuxrat"),
        )
        conn.commit()
        print(f"\nAPPLIED: moved cross_bot_events rows={n_ce}, reports renamed={n_rep}")
        rows2 = period_ranking("month", ref)
        print("\n=== AFTER top 5 ===")
        for i, row in enumerate(rows2[:5], 1):
            print(i, row.get("employee"), row.get("points"), row.get("tg_id"))
    conn.close()


if __name__ == "__main__":
    main()