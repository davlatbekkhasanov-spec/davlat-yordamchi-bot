"""DMBoard HTML parse + Telegram text for take/complete."""

from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from dmboard_parse import (
    format_document_lines,
    login_retry_seconds,
    parse_board,
    parse_executors,
    parse_login_flash,
    parse_operator_stats_csv,
    parse_task_spec,
    spec_comment,
    spec_wait,
    sum_completed_schet_lines,
)
from dmboard_watch import format_done_message, format_taken_message
from employee_registry import CANONICAL_ABDULLO, CANONICAL_PULAT, canonical_employee_name, tsd_credit_employee

BOARD = """
<div class="columns">
  <section class="column" data-status="queue">
    <a class="task sla-warn" href="/tasks/2dc932db-ddd1-11f1-a319-d85ed3ae80d9">
      <span class="task-number">00-00009350</span>
      <span class="task-line">Центральный склад · Счет+Расход. (МХ)2</span>
      <span class="task-meta">
        <span>0 стр.</span>
        <span>Санжар ака Паспортный стол</span>
      </span>
    </a>
  </section>
  <section class="column" data-status="inProgress">
    <a class="task sla-ok" href="/tasks/45700be4-ddcf-11f1-a319-d85ed3ae80d9">
      <span class="task-number">00-00009346</span>
      <span class="task-line">Центральный склад · Счет+Расход. (МХ)2</span>
      <span class="task-meta">
        <span>13 стр.</span>
        <span>ТСД И Шохжахон</span>
        <span>Ибодуллоев Шохжахон</span>
        <span>Дяд Алик  Микрарайон</span>
      </span>
    </a>
  </section>
  <section class="column" data-status="completed">
    <a class="task sla-ok" href="/tasks/3c08b7da-ddcc-11f1-a319-d85ed3ae80d9">
      <span class="task-number">00-00009345</span>
      <span class="task-timer">19:56</span>
      <span class="task-line">Центральный склад · Счет+Расход. (МХ)2</span>
      <span class="task-meta">
        <span>4 стр.</span>
        <span>ТСД И Шохжахон</span>
        <span>Ибодуллоев Шохжахон</span>
        <span>Хикмат ака (Фортуна)</span>
      </span>
    </a>
  </section>
</div>
"""

SPEC = """
<dl class="spec">
  <div><dt>Контрагент</dt><dd>Хикмат ака (Фортуна)</dd></div>
  <div><dt>Ожидание в очереди</dt><dd class="num">3:30</dd></div>
  <div><dt>Время сборки</dt><dd class="num">19:56</dd></div>
  <div><dt>Комментарий</dt><dd>A-14</dd></div>
</dl>
<table class="grid">
  <tbody>
    <tr>
      <td>Ибодуллоев Шохжахон<span class="badge">основной</span></td>
      <td>И Шохжахон</td>
    </tr>
  </tbody>
</table>
"""


def test_parse_board_columns():
    cards = parse_board(BOARD)
    by_status = {c["status"]: c for c in cards}
    assert by_status["queue"]["number"] == "00-00009350"
    assert by_status["queue"]["worker"] == ""
    assert by_status["queue"]["counterparty"] == "Санжар ака Паспортный стол"
    assert by_status["inProgress"]["worker"] == "Ибодуллоев Шохжахон"
    assert by_status["inProgress"]["tsd"] == "И Шохжахон"
    assert by_status["completed"]["uid"] == "3c08b7da-ddcc-11f1-a319-d85ed3ae80d9"


def test_inprogress_lone_staff_name_is_worker():
    html = """
    <section class="column" data-status="inProgress">
      <a class="task" href="/tasks/ziyo">
        <span class="task-number">00-00024985</span>
        <span class="task-line">Центральный склад · Перемещ. товаров (МХ)</span>
        <span class="task-meta">
          <span>1 стр.</span>
          <span>Равшанов Зиёдулло</span>
        </span>
      </a>
    </section>
    """
    card = parse_board(html)[0]
    assert card["worker"] == "Равшанов Зиёдулло"
    assert card["counterparty"] == ""


def test_spec_wait_and_comment():
    spec = parse_task_spec(SPEC)
    assert spec_wait(spec) == "3:30"
    assert spec_comment(spec) == "A-14"
    assert parse_executors(SPEC) == ["Ибодуллоев Шохжахон"]


def test_canonical_1c_names():
    assert canonical_employee_name("Ибодуллоев Шохжахон") == "Ibodullaev Shoxijaxon"
    assert canonical_employee_name("Анваров Даврбек") == "Anvarov Daurbek"
    from employee_registry import CANONICAL_ASADBEK, CANONICAL_DAVRBEK

    assert tsd_credit_employee("Анваров Даврбек") == CANONICAL_ASADBEK
    assert tsd_credit_employee("А Даврбек") == CANONICAL_ASADBEK
    assert tsd_credit_employee("ТСД А Даврбек") == CANONICAL_ASADBEK
    assert tsd_credit_employee("Зайниддинов Диёрбек") == CANONICAL_DAVRBEK
    assert tsd_credit_employee("З Диёрбек") == CANONICAL_DAVRBEK


def test_sum_completed_schet_lines():
    cards = parse_board(BOARD)
    totals = sum_completed_schet_lines(cards)
    assert totals == {"Ибодуллоев Шохжахон": 4}


def test_taken_and_done_text():
    card = parse_board(BOARD)[1]
    spec = parse_task_spec(SPEC)
    taken = format_taken_message(card, spec, "Ибодуллоев Шохжахон")
    done = format_done_message(parse_board(BOARD)[2], spec, "Ибодуллоев Шохжахон")
    assert "Шохжахон взял заказ" in taken
    assert "Ibodullaev" not in taken
    assert "Shoxijaxon" not in taken
    assert "3:30" in taken
    assert "закончил сборку" in done
    assert "Комментарий (места): <b>A-14</b>" in done
    daurbek_taken = format_taken_message(
        card,
        spec,
        "Анваров Даврбек",
        free_names=["Ravshanov Oxunjon", CANONICAL_ABDULLO],
    )
    assert "Пулат взял заказ" in daurbek_taken
    assert "Rajabboev" not in daurbek_taken
    assert "Daurbek" not in daurbek_taken
    assert "Свободные сотрудники" in daurbek_taken
    assert "Сборщик — Охунжон" in daurbek_taken
    assert "Кладовщик — Абдулло" in daurbek_taken
    assert "мест хранения" not in daurbek_taken
    assert "Ravshanov" not in daurbek_taken
    assert "Oxunjon" not in daurbek_taken
    diyor_done = format_done_message(parse_board(BOARD)[2], spec, "Зайниддинов Диёрбек")
    assert "Абдулло закончил сборку" in diyor_done
    assert "Mustafoev" not in diyor_done
    assert "Abdullo" not in diyor_done
    early = dict(card, lines="1 стр.")
    late_spec = dict(spec, **{"Строк всего": "43", "Строк отбора": "43"})
    taken_full = format_taken_message(early, late_spec, "Равшанов Зиёдулло")
    assert "43 стр." in taken_full
    assert "1 стр." not in taken_full
    assert format_document_lines({"lines": "1 стр."}, {"Строк всего": "43"}) == "43 стр."


def test_operator_stats_csv_strok():
    csv = (
        "\ufeffDMBoard — статистика по исполнителям\n"
        "Период;2026-11-12 — 2026-11-12\n"
        "\n"
        "Исполнитель;Заданий;Строк;Сек/задание\n"
        "Ravshnov Oxunjon;21;127;571,4\n"
        "Анваров Даврбек;4;9;267,5\n"
        "Равшанов Зиёдулло;6;84;2337,2\n"
    )
    totals = parse_operator_stats_csv(csv)
    assert totals["Ravshnov Oxunjon"] == 127
    assert totals["Анваров Даврбек"] == 9
    assert totals["Равшанов Зиёдулло"] == 84


def test_login_lockout_backoff():
    html = '<div class="flash flash-err">Учётная запись заблокирована. Повторите через 14 мин.</div>'
    flash = parse_login_flash(html)
    assert "заблокирована" in flash
    assert login_retry_seconds(flash, 401) == 14 * 60 + 30
