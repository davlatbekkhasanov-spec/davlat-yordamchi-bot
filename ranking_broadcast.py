"""Period bo'yicha yig'ilgan ochko reytingi."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Awaitable, Callable

from dataclasses import dataclass

import re

from daily_report_card import (
    BOT_ORDER,
    HUB_CATEGORY_BOT_KEYS,
    LeaderRow,
    score_bot_summary,
    _fmt_clock,
)
from cross_bot_hub import fetch_merged_latest_by_bot
from employee_tg_map import employee_name_variants, tg_ids_for_employee
from ranking_adjustments import period_adjustment_net

# Vaqtincha tatil (2026-08-21) — qaytarish: bo'sh qoldiring yoki o'chiring
RANKING_PAUSED_EMPLOYEES: frozenset[str] = frozenset({
    "Rajabboev Pulat",
    "Mustafoev Abdullo",
    "Shernazarov Tolib",
    "Anvarov Daurbek",
})


def ranking_employees(employees: list[str]) -> list[str]:
    if not RANKING_PAUSED_EMPLOYEES:
        return list(employees)
    return [e for e in employees if e not in RANKING_PAUSED_EMPLOYEES]


def init_schema(conn) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS ranking_broadcasts (
            day TEXT PRIMARY KEY,
            sent_at TEXT NOT NULL
        )
        """
    )
    conn.commit()


async def ranking_already_sent(db_fetchone, day_iso: str) -> bool:
    row = await db_fetchone(
        "SELECT 1 AS ok FROM ranking_broadcasts WHERE day = ? LIMIT 1",
        (day_iso,),
    )
    return row is not None


async def mark_ranking_sent(db_execute, day_iso: str) -> None:
    await db_execute(
        """
        INSERT OR REPLACE INTO ranking_broadcasts(day, sent_at)
        VALUES (?, ?)
        """,
        (day_iso, datetime.now().isoformat(timespec="seconds")),
    )


def period_start(period: str) -> date:
    y, m = map(int, period.split("-"))
    return date(y, m, 2)


def period_days_through(period: str, ref: date) -> list[str]:
    start = period_start(period)
    if ref < start:
        return []
    out: list[str] = []
    d = start
    while d <= ref:
        out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def _martekovka_poz(summary: str) -> int:
    sl = (summary or "").lower()
    poz_m = re.search(r"poz\s*(\d+)", sl)
    if poz_m:
        return int(poz_m.group(1))
    jami_m = re.search(r"jami\s*(\d+)", sl)
    return int(jami_m.group(1)) if jami_m else 0


async def _bot_points_in_period(
    tg_ids: set[int],
    days: list[str],
    *,
    ref_date: date | None = None,
) -> tuple[int, int]:
    """Satellite bot ballari. Hub kategoriyalar reports da; martekovka — tarixiy duplicate."""
    today_iso = ref_date.isoformat() if ref_date else None
    bot_pts = 0
    work_sec = 0
    for day_iso in days:
        ev = await fetch_merged_latest_by_bot(tg_ids, day_iso)
        for key in BOT_ORDER:
            if key not in ev:
                continue
            if key in HUB_CATEGORY_BOT_KEYS:
                # Bugun: faqat reports (5 poz = 1). O'tgan kunlar: eski reyting (1:1 poz bot qatlami).
                if key == "martekovka":
                    if today_iso and day_iso == today_iso:
                        continue
                    poz = _martekovka_poz(ev[key])
                    if poz > 0:
                        bot_pts += poz
                continue
            sc, ws = score_bot_summary(key, ev[key])
            bot_pts += sc
            work_sec += ws
    return bot_pts, work_sec


async def build_team_rankings(
    ref_date: date,
    *,
    employees: list[str],
    sum_period_total: Callable[[str, str], Awaitable[int]],
    get_period_key: Callable[[date | None], str],
    employee_tg_map: dict[str, int],
    db_fetchone=None,
) -> tuple[list[LeaderRow], int, str]:
    period = get_period_key(ref_date)
    days = period_days_through(period, ref_date)
    scores: list[tuple[str, int, int]] = []

    for emp in employees:
        cat_pts = 0
        for name in employee_name_variants(emp):
            cat_pts += await sum_period_total(period, name)
        bot_pts = 0
        work_sec = 0
        tg_set = tg_ids_for_employee(emp, employee_tg_map=employee_tg_map)
        if tg_set and days:
            bot_pts, work_sec = await _bot_points_in_period(tg_set, days, ref_date=ref_date)
        adj_pts = 0
        if db_fetchone is not None:
            adj_pts = await period_adjustment_net(db_fetchone, period, emp)
        scores.append((emp, cat_pts + bot_pts + adj_pts, work_sec))

    scores.sort(key=lambda x: (-x[1], x[0]))
    max_sc = max((s[1] for s in scores), default=0)
    active = len([s for s in scores if s[1] > 0])
    leaders: list[LeaderRow] = []
    for i, (name, pts, wsec) in enumerate(scores, 1):
        pct = int(100 * pts / max_sc) if max_sc and pts > 0 else 0
        leaders.append(
            LeaderRow(
                rank=i,
                name=name,
                score=pts,
                work_time=_fmt_clock(wsec),
                pct=pct,
            )
        )
    return leaders, active, period


_MEDALS = {1: "🥇", 2: "🥈", 3: "🥉"}

# 1-o‘rin va 2-o‘rin farqi shundan katta bo‘lsa — lider alohida blokda
LEADER_SCORE_GAP = 2000


@dataclass(frozen=True)
class RankingLayout:
    """PNG/matn chiqish: ixtiyoriy ajratilgan lider + raqamli ro‘yxat."""

    gap_leader: LeaderRow | None
    list_rows: list[LeaderRow]


def apply_leader_gap_layout(leaders: list[LeaderRow]) -> RankingLayout:
    if (
        len(leaders) >= 2
        and leaders[0].score > 0
        and leaders[0].score - leaders[1].score > LEADER_SCORE_GAP
    ):
        gap = leaders[0]
        rest: list[LeaderRow] = []
        for i, row in enumerate(leaders[1:], start=1):
            rest.append(
                LeaderRow(
                    rank=i,
                    name=row.name,
                    score=row.score,
                    work_time=row.work_time,
                    pct=row.pct,
                )
            )
        return RankingLayout(gap_leader=gap, list_rows=rest)
    return RankingLayout(gap_leader=None, list_rows=list(leaders))


def format_ranking_lines(
    period: str,
    ref_date: date,
    leaders: list[LeaderRow],
    active: int,
) -> list[str]:
    layout = apply_leader_gap_layout(leaders)
    lines = [
        f"Период (2-я дата): {period}",
        f"Состояние: {ref_date.isoformat()}",
        "",
    ]
    lines.append("🏆 РЕЙТИНГ:")
    if layout.gap_leader:
        gl = layout.gap_leader
        wt = f" · ⏱ {gl.work_time}" if gl.work_time and gl.work_time != "00:00" else ""
        lines.append(f"🔥 ЛИДЕР — {gl.name} — {gl.score} очков ({gl.pct}%){wt}")
        lines.append("")
    for row in layout.list_rows:
        medal = _MEDALS.get(row.rank, f"{row.rank}.")
        wt = f" · ⏱ {row.work_time}" if row.work_time and row.work_time != "00:00" else ""
        lines.append(f"{medal} {row.name} — {row.score} очков ({row.pct}%){wt}")
    lines.append("")
    lines.append(f"Активных сотрудников: {active} / {len(leaders)}")
    lines.append("Очки = категории периода + вспомогательные боты (накопительно)")
    return lines
