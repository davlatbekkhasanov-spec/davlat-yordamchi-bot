"""Undo mistaken Yunus → Shuxrat tg_id merge from Dec 2026 roster patch."""

from __future__ import annotations

import logging
import sqlite3
from typing import Any

from employee_registry import CANONICAL_SHUXRAT, CANONICAL_YUNUS, SHUXRAT_TG_ID, YUNUS_TG_ID

log = logging.getLogger(__name__)

# Shuxrat registered as a new employee; history before this stays on Yunus.
SHUXRAT_FIRST_DAY = "2026-12-08"
_META_KEY = "yunus_shuxrat_split_v1"


def _counts(conn: sqlite3.Connection) -> dict[str, int]:
    ce_shux_before = conn.execute(
        "SELECT COUNT(*) FROM cross_bot_events WHERE tg_id=? AND day<?",
        (SHUXRAT_TG_ID, SHUXRAT_FIRST_DAY),
    ).fetchone()[0]
    rep_shux_yunus_name = conn.execute(
        """SELECT COUNT(*) FROM reports WHERE tg_id=? AND employee LIKE 'Sagdullaev%Yunus%'""",
        (SHUXRAT_TG_ID,),
    ).fetchone()[0]
    rep_shux_wrong = conn.execute(
        "SELECT COUNT(*) FROM reports WHERE tg_id=? AND day<?",
        (SHUXRAT_TG_ID, SHUXRAT_FIRST_DAY),
    ).fetchone()[0]
    return {
        "cross_bot_shux_before_first_day": int(ce_shux_before or 0),
        "reports_shux_tg_yunus_name": int(rep_shux_yunus_name or 0),
        "reports_shux_tg_before_first_day": int(rep_shux_wrong or 0),
    }


def repair_yunus_shuxrat_attribution(db_path: str, *, apply: bool = True) -> dict[str, Any]:
    """Reassign hub metrics wrongly stored on Shuxrat tg_id back to Yunus."""
    conn = sqlite3.connect(db_path, timeout=60)
    try:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS hub_seed_meta (
                key TEXT PRIMARY KEY, value TEXT NOT NULL)"""
        )
        done = conn.execute(
            "SELECT 1 FROM hub_seed_meta WHERE key=?", (_META_KEY,)
        ).fetchone()
        before = _counts(conn)
        if done and not (before["cross_bot_shux_before_first_day"] or before["reports_shux_tg_before_first_day"]):
            return {"skipped": True, "before": before, "moved": {}}

        moved: dict[str, int] = {}
        if apply:
            cur = conn.cursor()
            moved["cross_bot_events"] = cur.execute(
                "UPDATE cross_bot_events SET tg_id=? WHERE tg_id=? AND day<?",
                (YUNUS_TG_ID, SHUXRAT_TG_ID, SHUXRAT_FIRST_DAY),
            ).rowcount
            moved["reports_tg_yunus_name"] = cur.execute(
                """UPDATE reports SET tg_id=? WHERE tg_id=? AND employee LIKE 'Sagdullaev%Yunus%'""",
                (YUNUS_TG_ID, SHUXRAT_TG_ID),
            ).rowcount
            moved["reports_before_first_day"] = cur.execute(
                """UPDATE reports SET tg_id=?, employee=?
                   WHERE tg_id=? AND day<?""",
                (YUNUS_TG_ID, CANONICAL_YUNUS, SHUXRAT_TG_ID, SHUXRAT_FIRST_DAY),
            ).rowcount
            moved["reports_shuxrat_name_before"] = cur.execute(
                """UPDATE reports SET tg_id=?, employee=?
                   WHERE employee=? AND day<?""",
                (YUNUS_TG_ID, CANONICAL_YUNUS, CANONICAL_SHUXRAT, SHUXRAT_FIRST_DAY),
            ).rowcount
            conn.execute(
                "INSERT OR REPLACE INTO employee_links(tg_id, employee) VALUES (?, ?)",
                (YUNUS_TG_ID, CANONICAL_YUNUS),
            )
            conn.execute(
                "INSERT OR REPLACE INTO employee_links(tg_id, employee) VALUES (?, ?)",
                (SHUXRAT_TG_ID, CANONICAL_SHUXRAT),
            )
            conn.execute(
                "INSERT OR REPLACE INTO hub_seed_meta(key, value) VALUES (?, ?)",
                (_META_KEY, SHUXRAT_FIRST_DAY),
            )
            conn.commit()
        after = _counts(conn)
        return {"skipped": False, "before": before, "after": after, "moved": moved, "apply": apply}
    finally:
        conn.close()


async def migrate_yunus_shuxrat_attribution(db_exec, db_fetchone) -> dict[str, Any]:
    """Async wrapper for bot startup."""
    from cross_bot_hub import DB_PATH

    res = repair_yunus_shuxrat_attribution(DB_PATH, apply=True)
    if res.get("skipped"):
        return res
    moved = res.get("moved") or {}
    if any(moved.values()):
        log.info(
            "Yunus/Shuxrat split: cross_bot=%s reports_name=%s reports_day=%s",
            moved.get("cross_bot_events"),
            moved.get("reports_tg_yunus_name"),
            moved.get("reports_before_first_day"),
        )
    return res