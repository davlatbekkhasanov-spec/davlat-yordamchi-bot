"""Lider ajratish: 1-2 farq > 2000 ochko."""

from daily_report_card import LeaderRow
from ranking_broadcast import LEADER_SCORE_GAP, apply_leader_gap_layout
from ranking_html import build_ranking_html
from datetime import date


def _row(rank: int, name: str, score: int, pct: int = 50) -> LeaderRow:
    return LeaderRow(rank=rank, name=name, score=score, work_time="01:00:00", pct=pct)


def test_no_split_when_gap_at_threshold():
    leaders = [_row(1, "A", 5000), _row(2, "B", 5000 - LEADER_SCORE_GAP)]
    layout = apply_leader_gap_layout(leaders)
    assert layout.gap_leader is None
    assert len(layout.list_rows) == 2
    assert layout.list_rows[0].rank == 1


def test_split_when_gap_above_threshold():
    leaders = [_row(1, "Yunus", 8139, 100), _row(2, "Other", 3775, 46)]
    layout = apply_leader_gap_layout(leaders)
    assert layout.gap_leader is not None
    assert layout.gap_leader.name == "Yunus"
    assert layout.gap_leader.score == 8139
    assert len(layout.list_rows) == 1
    assert layout.list_rows[0].rank == 1
    assert layout.list_rows[0].name == "Other"


def test_renumber_three_plus():
    leaders = [
        _row(1, "Top", 9000, 100),
        _row(2, "Mid", 3000, 33),
        _row(3, "Low", 1000, 11),
    ]
    layout = apply_leader_gap_layout(leaders)
    assert layout.gap_leader.name == "Top"
    assert [r.rank for r in layout.list_rows] == [1, 2]
    assert [r.name for r in layout.list_rows] == ["Mid", "Low"]


def test_html_includes_gap_leader_block():
    leaders = [_row(1, "L", 8139), _row(2, "S", 3775)]
    html = build_ranking_html("2026-12", date(2026, 12, 12), leaders, active=2)
    assert "ranking-gap-leader--dream" in html
    assert "ranking-gap-leader--xl" in html
    assert "ranking-gap-avatar-halo" in html
    assert "🔥" in html
    assert "👑" in html
    assert "Лидер" in html
    assert "ranking-gap-avatar--initials" in html
    assert "3775" in html or "+3" in html  # formatted points
    # Ro‘yxatda birinchi raqam — asl 2-o‘rin
    assert "rank-tier-green-1" in html


def test_html_gap_leader_with_avatar_uri():
    leaders = [_row(1, "Sagdullaev Yunus", 8139), _row(2, "S", 3775)]
    tiny_png = b"\x89PNG\r\n\x1a\n" + b"\0" * 32
    html = build_ranking_html(
        "2026-12",
        date(2026, 12, 12),
        leaders,
        active=2,
        gap_leader_avatar=tiny_png,
    )
    assert "ranking-gap-avatar" in html
    assert "data:image/png;base64," in html
    assert "ranking-gap-avatar--initials" not in html