"""Reyting PNG — barcha UI matnlar rus tilida."""

from datetime import date

from daily_report_card import LeaderRow
from ranking_broadcast import format_ranking_lines
from ranking_html import build_ranking_html


def _row(rank: int, name: str, score: int) -> LeaderRow:
    return LeaderRow(rank=rank, name=name, score=score, work_time="00:30", pct=10)


def test_ranking_html_russian_labels():
    leaders = [_row(i, f"E{i}", 1000 - i * 10) for i in range(1, 6)]
    html = build_ranking_html("2026-12", date(2026, 12, 12), leaders, active=5)
    assert "Жамоа" not in html
    assert "нафар" not in html
    assert "ҚОЛГАН" not in html
    assert "ЯШИЛ" not in html
    assert "рейтинг tizimi" not in html.lower()
    assert "Рейтинг команды" in html
    assert "ЗЕЛЁНАЯ ЗОНА" in html
    assert "ОСТАЛЬНАЯ КОМАНДА" in html
    assert "Всего очков" in html
    assert "Активные сотрудники" in html
    assert " очко</" not in html and " очко " not in html


def test_format_ranking_lines_russian():
    leaders = [_row(1, "A", 100), _row(2, "B", 50)]
    lines = format_ranking_lines("2026-12", date(2026, 12, 12), leaders, active=2)
    text = "\n".join(lines)
    assert "ochko" not in text
    assert "Holat:" not in text
    assert "Состояние:" in text
    assert "очков" in text
    assert "РЕЙТИНГ:" in text