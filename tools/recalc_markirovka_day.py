#!/usr/bin/env python3
"""Kunlik Маркеровка/Фасовка reports ni hub poz bo'yicha qayta yozish (5 poz = 1 ball)."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]


def _today_tashkent() -> str:
    return datetime.now(ZoneInfo(os.getenv("TZ", "Asia/Tashkent"))).date().isoformat()


def _snapshot_mk(conn: sqlite3.Connection, day: str) -> dict[str, int]:
    cur = conn.execute(
        """
        SELECT employee, MAX(value) AS v FROM reports
        WHERE day = ? AND category IN ('Маркеровка', 'Фасовка')
        GROUP BY employee
        """,
        (day,),
    )
    return {str(r[0]): int(r[1] or 0) for r in cur.fetchall()}


def _patch_hub_conn(db_path: str) -> sqlite3.Connection:
    os.environ["DB_PATH"] = db_path
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    import cross_bot_hub as hub

    try:
        hub._conn.close()
    except Exception:
        pass
    hub._conn = sqlite3.connect(db_path, check_same_thread=False, timeout=30)
    hub._conn.row_factory = sqlite3.Row
    hub._conn.execute("PRAGMA journal_mode=WAL;")
    hub._conn.execute("PRAGMA busy_timeout=30000;")
    hub.DB_PATH = db_path
    hub.hub_conn = hub._conn
    return hub._conn


def _orphan_fixes(conn: sqlite3.Connection, day: str, before: dict[str, int]) -> list[dict]:
    """Hub event yo'q, lekin reports da eski 1:1 ball qolgan xodimlar."""
    from metrics_import import period_key_for_day

    fixes: list[dict] = []
    period = period_key_for_day(day)
    now = datetime.now().isoformat(timespec="seconds")
    cur = conn.cursor()
    rows = cur.execute(
        """
        SELECT id, employee, category, value, tg_id FROM reports
        WHERE day = ? AND category IN ('Маркеровка', 'Фасовка')
        """,
        (day,),
    ).fetchall()
    by_emp: dict[str, dict] = {}
    for r in rows:
        emp = str(r["employee"])
        by_emp.setdefault(emp, {"old": 0, "tg_id": r["tg_id"], "rows": []})
        by_emp[emp]["old"] = max(by_emp[emp]["old"], int(r["value"] or 0))
        by_emp[emp]["rows"].append(int(r["id"]))
        if r["tg_id"]:
            by_emp[emp]["tg_id"] = r["tg_id"]

    event_tg = {
        int(r[0])
        for r in cur.execute(
            "SELECT DISTINCT tg_id FROM cross_bot_events WHERE day = ? AND bot_key = 'martekovka'",
            (day,),
        ).fetchall()
    }

    for emp, meta in by_emp.items():
        tg = meta.get("tg_id")
        if tg and int(tg) in event_tg:
            continue
        old = int(meta["old"])
        new = old // 5
        if old == new:
            continue
        fixes.append(
            {
                "employee": emp,
                "tg_id": tg,
                "source": "orphan_reports",
                "old_points": old,
                "new_points": new,
                "inferred_poz": old,
            }
        )
        cur.execute(
            "DELETE FROM reports WHERE day = ? AND employee = ? AND category IN ('Маркеровка', 'Фасовка')",
            (day, emp),
        )
        if new > 0:
            cur.execute(
                """
                INSERT INTO reports(day, period, tg_id, employee, category, value, created_at)
                VALUES (?,?,?,?,?,?,?)
                """,
                (day, period, int(tg or 0), emp, "Маркеровка", new, now),
            )
    conn.commit()
    return fixes


async def _replay_day(day: str) -> int:
    from hub_reports_sync import replay_hub_categories_for_day

    return await replay_hub_categories_for_day(day)


def recalc(db_path: str, day: str, *, apply: bool) -> dict:
    conn = _patch_hub_conn(db_path)
    before = _snapshot_mk(conn, day)
    replay_n = 0
    orphan: list[dict] = []
    if apply:
        replay_n = asyncio.run(_replay_day(day))
        orphan = _orphan_fixes(conn, day, before)
        conn.commit()
    after = _snapshot_mk(conn, day)

    changes: list[dict] = []
    emps = sorted(set(before) | set(after))
    for emp in emps:
        old = int(before.get(emp, 0))
        new = int(after.get(emp, 0))
        if not apply:
            # dry-run: predict from hub events only
            from cross_bot_hub import _replay_merged_by_bot
            from daily_report_card import score_bot_summary
            from hub_reports_sync import employee_for_tg
            from employee_tg_map import tg_ids_for_employee

            tg_row = conn.execute(
                "SELECT tg_id FROM reports WHERE day = ? AND employee = ? LIMIT 1",
                (day, emp),
            ).fetchone()
            tg_set = set()
            if tg_row and tg_row[0]:
                tg_set.add(int(tg_row[0]))
            for tid in tg_ids_for_employee(emp):
                tg_set.add(int(tid))
            new_pred = 0
            for tid in tg_set:
                ev_rows = conn.execute(
                    """
                    SELECT bot_key, summary, id FROM cross_bot_events
                    WHERE day = ? AND tg_id = ? ORDER BY id ASC
                    """,
                    (day, tid),
                ).fetchall()
                merged = _replay_merged_by_bot(ev_rows)
                new_pred = max(new_pred, score_bot_summary("martekovka", merged.get("martekovka", ""))[0])
            if new_pred == 0 and old > 0 and not tg_set:
                new_pred = old // 5
            elif new_pred == 0 and old > 0:
                has_ev = conn.execute(
                    "SELECT 1 FROM cross_bot_events WHERE day=? AND tg_id=? AND bot_key='martekovka' LIMIT 1",
                    (day, next(iter(tg_set)) if tg_set else -1),
                ).fetchone()
                if not has_ev:
                    new_pred = old // 5
            new = new_pred
        if old != new:
            changes.append({"employee": emp, "old_points": old, "new_points": new, "delta": new - old})

    import cross_bot_hub as hub

    try:
        hub._conn.close()
    except Exception:
        pass

    return {
        "day": day,
        "apply": apply,
        "db": db_path,
        "replay_employees": replay_n,
        "orphan_fixes": orphan,
        "records_changed": len(changes),
        "changes": changes,
        "before": before,
        "after": after if apply else {e: before.get(e, 0) for e in before},
    }


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--db", default=os.environ.get("DB_PATH", "/data/data.db"))
    p.add_argument("--day", default=_today_tashkent())
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    apply = not args.dry_run
    out = recalc(args.db, args.day, apply=apply)
    if not apply:
        out["after"] = {c["employee"]: c["new_points"] for c in out["changes"]}
        for emp, pts in out["before"].items():
            if emp not in {c["employee"] for c in out["changes"]}:
                out["after"][emp] = pts
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()