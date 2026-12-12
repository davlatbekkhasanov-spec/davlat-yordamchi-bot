"""Kelishilgan ball qoidalari — faceid dan tashqari faqat pozitsiya/birlik."""

from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from daily_report_card import _ceil_minutes, markirovka_points_from_poz, score_bot_summary


def test_ceil_minutes():
    assert _ceil_minutes(0) == 0
    assert _ceil_minutes(1) == 1
    assert _ceil_minutes(60) == 1
    assert _ceil_minutes(61) == 2
    assert _ceil_minutes(24 * 60 + 42) == 25


def test_omborga():
    pts, sec = score_bot_summary("omborga", "Reys 9, ish 24:42, dam 14:22")
    assert pts == 9 * 2
    assert sec == 0
    assert score_bot_summary("omborga", "Reys 0, ish 0:00, dam 5:00") == (0, 0)


def test_ombor():
    assert score_bot_summary("ombor", "Ombor (jami): 1 ta, ish vaqti 1377 soniya") == (1, 0)
    assert score_bot_summary("ombor", "ish vaqti 0 soniya") == (0, 0)


def test_yuk():
    assert score_bot_summary("yuk", "Yuk (yakun): poz 3") == (3, 0)
    assert score_bot_summary("yuk", "Yuk (jami): ish vaqti 6840 soniya") == (0, 0)


def test_sklad():
    assert score_bot_summary("sklad", "Sklad (forward jami): sanaldi 5") == (5, 0)


def test_ishxona():
    assert score_bot_summary("ishxona", "Ishxona: ochiq=2, yopilgan=0, rad=0") == (-80, 0)
    assert score_bot_summary("ishxona", "Ishxona: ochiq=0, yopilgan=1, rad=0") == (0, 0)
    assert score_bot_summary("ishxona", "admin_card\n\n✅ Бартараф этилди") == (0, 0)
    assert score_bot_summary("ishxona", "Shikoyat (Tolib): test") == (-40, 0)


def test_mesta():
    assert score_bot_summary(
        "mesta", "Mesta: poz 10, ish 27:00, dam 0:00, tejash 3:00, bekor 0:00"
    ) == (10, 0)
    assert score_bot_summary(
        "mesta", "Mesta: poz 33, ish 13:30, dam 0:00, tejash 1:25:30, bekor 0:00, kaizen 28"
    ) == (33, 0)
    assert score_bot_summary("mesta", "Mesta: poz 0, ish 0:00, dam 0:00, bekor 0:00") == (0, 0)


def test_inventarizatsiya():
    s = (
        "Inventarizatsiya: poz 270, ish 2:28:25, dam 08:39, "
        "tejash 6:22:56, bekor 00:00, kaizen 409"
    )
    assert score_bot_summary("inventarizatsiya", s) == (270, 0)


def test_omborga_no_time_component():
    pts, sec = score_bot_summary("omborga", "Reys 18, yuk 522m, ish 982:00, dam 6:12")
    assert pts == 36
    assert sec == 0


def test_martekovka_five_poz_per_point():
    assert markirovka_points_from_poz(4) == 0
    assert markirovka_points_from_poz(5) == 1
    assert markirovka_points_from_poz(9) == 1
    assert markirovka_points_from_poz(10) == 2
    assert score_bot_summary("martekovka", "Markirovka: poz 10") == (2, 0)
    assert score_bot_summary("martekovka", "Markirovka: poz 0") == (0, 0)


def test_faceid():
    assert score_bot_summary("faceid", "Face ID: ball=-60 kech=10 qarz=242 bonus=0") == (-60, 0)
    assert score_bot_summary("faceid", "Face ID: ball=23 kech=7 bonus=30") == (23, 0)
    assert score_bot_summary("faceid", "") == (0, 0)


if __name__ == "__main__":
    test_ceil_minutes()
    test_omborga()
    test_ombor()
    test_yuk()
    test_sklad()
    test_ishxona()
    test_mesta()
    test_inventarizatsiya()
    test_faceid()
    test_omborga_no_time_component()
    print("PASS test_score_rules")