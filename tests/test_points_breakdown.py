from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from daily_report_card import BotRow, CategoryRow, DailyReportCardData
from points_breakdown import explain_bot_formula, format_daily_breakdown_html


def test_explain_proverka_poz_and_bonus():
    pts, formula = explain_bot_formula(
        "proverka",
        "Проверка сборки: poz 10, ish 10:00, dam 00:00, tejash 10:00, bekor 00:00, kaizen 5",
    )
    assert pts == 15
    assert "10 поз" in formula
    assert "бонус 5" in formula


def test_category_formula_proverka_not_one_to_one():
    from points_breakdown import explain_category_formula

    card = DailyReportCardData(
        day_iso="2026-10-27",
        employee="Test",
        period="2026-10",
        categories=[
            CategoryRow(name="Проверка сборки", added=29, today=29, period=29, norm=29),
        ],
        hub_events={
            "proverka": "Проверка сборки: poz 24, ish 8:00, dam 00:00, tejash 10:00, bekor 00:00, kaizen 5",
        },
    )
    row = card.categories[0]
    formula = explain_category_formula(row, card)
    assert "бирлик (1:1)" not in formula
    assert "поз" in formula
    assert "бонус" in formula


def test_explain_omborga():
    pts, formula = explain_bot_formula(
        "omborga", "Reys 7, yuk 105m, ish 2:45, dam 0:14"
    )
    assert pts == 15  # 7*2 + ceil(165)/2 = 14+1
    assert "7×2" in formula


def test_format_daily_has_table():
    card = DailyReportCardData(
        day_iso="2026-06-08",
        employee="Test",
        period="2026-06",
        categories=[
            CategoryRow(name="Приход", added=56, today=56, period=100, norm=56),
        ],
        bots=[
            BotRow(
                key="omborga",
                label="Omborga",
                summary="Reys 5, ish 3:29, dam 1:10",
                score=12,
                metrics=[],
            ),
        ],
        cat_total=56,
        bot_total=12,
        grand_total=68,
    )
    text = format_daily_breakdown_html(card)
    assert "Приход" in text
    assert "+56" in text
    assert "JAMI" in text
    assert "+68" in text
    assert "OCHKO JADVALI" in text
    assert "<pre>" in text
    assert "Hisoblash" in text


def test_period_table_lines():
    from points_breakdown import _period_table_lines

    rows = [
        ("Sagdullaev Yunus", 1795, {"omborga": 0, "ombor": 1, "yuk": 0, "sklad": 0, "ishxona": 0}, 1796),
        ("Ruziboev Sindor", 735, {"omborga": 322, "ombor": 355, "yuk": 0, "sklad": 0, "ishxona": 0}, 1412),
    ]
    lines = _period_table_lines(rows)
    assert any("1796" in ln for ln in lines)
    assert any("1412" in ln for ln in lines)
    assert lines[0].startswith(" #") or lines[0].strip().startswith("#")


if __name__ == "__main__":
    test_explain_proverka_poz_and_bonus()
    test_category_formula_proverka_not_one_to_one()
    test_explain_omborga()
    test_format_daily_has_table()
    test_period_table_lines()
    print("PASS test_points_breakdown")
