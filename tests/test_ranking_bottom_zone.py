"""Oxirgi 3 o‘rin — qizil zona, chip ism yonida."""

from datetime import date

from daily_report_card import LeaderRow
from ranking_html import build_ranking_html, split_ranking_bottom_zone


def _row(rank: int, name: str, score: int) -> LeaderRow:
    return LeaderRow(rank=rank, name=name, score=score, work_time="00:30", pct=10 * rank)


def test_split_bottom_three():
    rows = [{"rank": i, "name": f"E{i}", "tier": "default", "medal": str(i)} for i in range(1, 9)]
    main, bottom = split_ranking_bottom_zone(rows)
    assert len(main) == 5
    assert len(bottom) == 3
    assert [b["rank"] for b in bottom] == [6, 7, 8]
    assert all(b["tier"] == "red-bottom" for b in bottom)
    assert all(b["chip"] == "НЕУДАЧНИК" for b in bottom)


def test_split_skipped_when_few_rows():
    rows = [{"rank": 1, "tier": "green-1", "medal": "1"}]
    main, bottom = split_ranking_bottom_zone(rows)
    assert len(main) == 1
    assert bottom == []


def test_html_bottom_chip_not_big_header():
    leaders = [_row(i, f"Emp{i}", 9000 - i * 500) for i in range(1, 9)]
    html = build_ranking_html("2026-12", date(2026, 12, 12), leaders, active=8)
    assert "rank-tier-red-bottom" in html
    assert html.count("НЕУДАЧНИК") == 3
    assert "НЕУДАЧНИКИ" not in html
    assert "Низкие показатели" not in html
    assert '<div class="zone-header' not in html.split("</style>")[-1]
    assert '<div class="zone-sub' not in html
    assert "Emp6" in html and "Emp8" in html
    assert html.count("Emp6") == 1