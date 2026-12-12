"""Period jamoa reytingi — korporativ PNG HTML."""

from __future__ import annotations

from datetime import date

from daily_report_card import LeaderRow, _fmt_footer_date
from ranking_avatar import leader_avatar_fields
from ranking_broadcast import apply_leader_gap_layout
from report_format import fmt_points
from report_html import _css_text, _env, _logo_b64

_MEDALS = {1: "1", 2: "2", 3: "3"}
_TIERS = {1: "green-1", 2: "green-2", 3: "green-3"}
_TOP_CHIPS = {1: "ТОП 1", 2: "ТОП 2", 3: "ТОП 3"}
_FIGHTER_CHIP = "БОРЦЫ"
_FIGHTER_RANKS = frozenset({4, 5})
_BOTTOM_CHIP = "НЕУДАЧНИК"
BOTTOM_ZONE_SIZE = 3


def _row_display_fields(rank: int) -> tuple[str, str | None, str | None]:
    """tier, chip, chip_tone uchun display rank."""
    if rank in _TOP_CHIPS:
        tier = _TIERS[rank]
        return tier, _TOP_CHIPS[rank], tier
    if rank in _FIGHTER_RANKS:
        return "yellow-mid", _FIGHTER_CHIP, "yellow"
    return "default", None, None


def split_ranking_bottom_zone(
    rows: list[dict],
    *,
    size: int = BOTTOM_ZONE_SIZE,
) -> tuple[list[dict], list[dict]]:
    """Raqamli ro‘yxatdagi oxirgi `size` ta o‘rin — alohida qizil zona."""
    if len(rows) <= size:
        return list(rows), []
    main = list(rows[:-size])
    bottom = []
    for r in rows[-size:]:
        bottom.append(
            {
                **r,
                "tier": "red-bottom",
                "medal": str(r["rank"]),
                "chip": _BOTTOM_CHIP,
                "chip_tone": "red",
            }
        )
    return main, bottom


def build_ranking_html(
    period: str,
    ref_date: date,
    leaders: list[LeaderRow],
    active: int,
    *,
    gap_leader_avatar: bytes | None = None,
) -> str:
    layout = apply_leader_gap_layout(leaders)
    display_rows = layout.list_rows

    rows = []
    for row in display_rows:
        pts = fmt_points(row.score)
        tier, chip, chip_tone = _row_display_fields(row.rank)
        rows.append(
            {
                "rank": row.rank,
                "medal": _MEDALS.get(row.rank, str(row.rank)),
                "tier": tier,
                "name": row.name,
                "score": row.score,
                "score_text": pts["text"],
                "score_cls": pts["cls"],
                "work_time": row.work_time or "00:00",
                "pct": row.pct,
                "zero": row.score <= 0,
                "chip": chip,
                "chip_tone": chip_tone,
            }
        )

    leaders_main, leaders_bottom = split_ranking_bottom_zone(rows)

    gap_leader_ctx = None
    if layout.gap_leader:
        gl = layout.gap_leader
        pts = fmt_points(gl.score)
        gap_leader_ctx = {
            "name": gl.name,
            "score": gl.score,
            "score_text": pts["text"],
            "score_cls": pts["cls"],
            "work_time": gl.work_time or "00:00",
            "pct": gl.pct,
            **leader_avatar_fields(gl.name, gap_leader_avatar),
        }

    top = layout.gap_leader or (leaders[0] if leaders else None)
    top_score = top.score if top else 0
    top_name = top.name if top and top.score > 0 else "—"
    total_score = sum(r.score for r in leaders)

    ctx = {
        "css": _css_text(),
        "logo_b64": _logo_b64(),
        "period": period,
        "ref_date": ref_date.isoformat(),
        "ref_date_fmt": _fmt_footer_date(ref_date.isoformat()),
        "team_size": len(leaders),
        "active": active,
        "top_score": top_score,
        "top_name": top_name,
        "total_score": total_score,
        "leaders": leaders_main,
        "bottom_leaders": leaders_bottom,
        "gap_leader": gap_leader_ctx,
        "gap_leader_mode": layout.gap_leader is not None,
    }
    return _env().get_template("ranking.html").render(**ctx)
