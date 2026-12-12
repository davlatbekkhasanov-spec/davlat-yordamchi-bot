"""4–5 o‘rinlar: sariq qator va chip БОРЦЫ."""

from datetime import date

from daily_report_card import LeaderRow
from ranking_html import _row_display_fields, build_ranking_html


def _row(rank: int, name: str, score: int) -> LeaderRow:
    return LeaderRow(rank=rank, name=name, score=score, work_time="00:30", pct=12)


def test_row_display_fields_fighters():
    assert _row_display_fields(4) == ("yellow-mid", "БОРЦЫ", "yellow")
    assert _row_display_fields(5) == ("yellow-mid", "БОРЦЫ", "yellow")
    assert _row_display_fields(6) == ("default", None, None)


def test_html_no_green_zone_header_yellow_fighters():
    leaders = [_row(i, f"Emp{i}", 9000 - i * 400) for i in range(1, 9)]
    html = build_ranking_html("2026-12", date(2026, 12, 12), leaders, active=8)
    body = html.split("</style>")[-1]
    assert '<div class="zone-header' not in body
    assert "ЗЕЛЁНАЯ ЗОНА" not in body
    assert "ОСТАЛЬНАЯ КОМАНДА" not in body
    assert html.count("БОРЦЫ") == 2
    assert "rank-tier-yellow-mid" in html
    assert "rank-chip-yellow" in html
    assert "Emp4" in html and "Emp5" in html