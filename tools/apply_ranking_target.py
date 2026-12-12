#!/usr/bin/env python3
"""Period reyting jami = target (ranking_adjustments offset).

Keyingi faoliyat: reports + bot ballari odatdagidek qo'shiladi; adjustment saqlanadi.

  python tools/apply_ranking_target.py --employee "Azatova Dilnoza" --period 2026-12 --target 6053
  python tools/apply_ranking_target.py ... --apply
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cross_bot_hub import DB_PATH, hub_conn as conn  # noqa: E402
from employee_tg_map import employee_name_variants, tg_ids_for_employee  # noqa: E402
from ranking_adjustments import init_schema, period_adjustment_net  # noqa: E402
from ranking_broadcast import _bot_points_in_period, period_days_through  # noqa: E402


def _fetchone(query: str, params: tuple = ()):
    cur = conn.execute(query, params)
    row = cur.fetchone()
    return row


def _fetchall(query: str, params: tuple = ()):
    return conn.execute(query, params).fetchall()


async def _adb_fetchone(query: str, params: tuple = ()):
    return _fetchone(query, params)


async def _adb_fetchall(query: str, params: tuple = ()):
    return _fetchall(query, params)


def _sum_period_total(period: str, employee: str) -> int:
    total = 0
    for name in employee_name_variants(employee):
        row = _fetchone(
            "SELECT COALESCE(SUM(value),0) AS s FROM reports WHERE period = ? AND employee = ?",
            (period, name),
        )
        total += int(row["s"] or 0)
    return total


def _employee_tg_map() -> dict[str, int]:
    rows = _fetchall("SELECT tg_id, employee FROM employee_links")
    return {r["employee"]: int(r["tg_id"]) for r in rows}


async def ranking_total(employee: str, period: str, ref_date: date) -> tuple[int, int, int, int]:
    cat = _sum_period_total(period, employee)
    tg_map = _employee_tg_map()
    tg_set = tg_ids_for_employee(employee, employee_tg_map=tg_map)
    days = period_days_through(period, ref_date)
    bot_pts, _w = (
        await _bot_points_in_period(tg_set, days, ref_date=ref_date)
        if tg_set and days
        else (0, 0)
    )
    adj = await period_adjustment_net(_adb_fetchone, period, employee)
    return cat + bot_pts + adj, cat, bot_pts, adj


def _insert_adjustment(
    *,
    period: str,
    day_iso: str,
    employee: str,
    kind: str,
    points: int,
    admin_tg_id: int,
) -> None:
    now_iso = datetime.now().isoformat(timespec="seconds")
    conn.execute(
        """
        INSERT INTO ranking_adjustments(period, day, employee, kind, points, admin_tg_id, created_at)
        VALUES (?,?,?,?,?,?,?)
        """,
        (period, day_iso, employee, kind, int(points), int(admin_tg_id), now_iso),
    )
    conn.commit()


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--employee", required=True)
    parser.add_argument("--period", required=True)
    parser.add_argument("--target", type=int, required=True)
    parser.add_argument("--ref-date", default="2026-12-12")
    parser.add_argument(
        "--admin-tg-id",
        type=int,
        default=int(os.getenv("ADMIN_IDS", "1432810519").replace(" ", "").split(",")[0]),
    )
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    conn.row_factory = sqlite3.Row
    init_schema(conn)
    print(f"DB_PATH={DB_PATH}")

    ref = date.fromisoformat(args.ref_date)
    total, cat, bot_pts, adj = await ranking_total(args.employee, args.period, ref)
    delta = args.target - total

    print(f"Employee: {args.employee}")
    print(f"Period: {args.period} ref={ref.isoformat()}")
    print(f"  category: {cat}  bot: {bot_pts}  adj: {adj}  TOTAL: {total}")
    print(f"  TARGET: {args.target}  DELTA: {delta:+d}")

    if delta == 0:
        return 0
    if not args.apply:
        print("Dry-run (--apply yo'q).")
        return 0

    if delta > 0:
        _insert_adjustment(
            period=args.period,
            day_iso=ref.isoformat(),
            employee=args.employee,
            kind="bonus",
            points=delta,
            admin_tg_id=args.admin_tg_id,
        )
    else:
        _insert_adjustment(
            period=args.period,
            day_iso=ref.isoformat(),
            employee=args.employee,
            kind="penalty",
            points=-delta,
            admin_tg_id=args.admin_tg_id,
        )

    total2, _, _, adj2 = await ranking_total(args.employee, args.period, ref)
    print(f"OK adj_net={adj2} TOTAL={total2}")
    return 0 if total2 == args.target else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))