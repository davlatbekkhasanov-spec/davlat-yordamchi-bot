"""DMBoard snapshot: seed once, then notify on take and complete."""

from __future__ import annotations

import os
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import asyncio

from dmboard_parse import parse_board
from dmboard_watch import (
    ensure_dmboard_schema,
    free_picker_names,
    process_snapshot,
    sync_schet_tsd_from_board,
)


def _db():
    conn = sqlite3.connect(":memory:")
    ensure_dmboard_schema(conn)

    async def db_exec(q, p=()):
        conn.execute(q, p)
        conn.commit()

    async def db_fetchone(q, p=()):
        return conn.execute(q, p).fetchone()

    return conn, db_exec, db_fetchone


def test_seed_then_take_and_done():
    conn, db_exec, db_fetchone = _db()
    sent: list[str] = []

    async def send(text: str):
        sent.append(text)

    async def fetch_task(_uid: str) -> str:
        return """
        <dl class="spec">
          <div><dt>Ожидание в очереди</dt><dd>2:33</dd></div>
          <div><dt>Время сборки</dt><dd>19:56</dd></div>
          <div><dt>Комментарий</dt><dd>B-7</dd></div>
        </dl>
        """

    card = {
        "uid": "u1",
        "status": "queue",
        "number": "00-1",
        "warehouse": "Центральный склад",
        "template": "Счет+Расход. (МХ)2",
        "lines": "4 стр.",
        "tsd": "",
        "worker": "",
        "counterparty": "Клиент",
    }

    async def run():
        seeded = await process_snapshot(
            [card],
            seeded=False,
            db_exec=db_exec,
            db_fetchone=db_fetchone,
            fetch_task=fetch_task,
            send=send,
        )
        assert seeded is True
        assert sent == []
        taken = dict(card, status="inProgress", worker="Ибодуллоев Шохжахон", tsd="И Шохжахон")
        await process_snapshot(
            [taken],
            seeded=True,
            db_exec=db_exec,
            db_fetchone=db_fetchone,
            fetch_task=fetch_task,
            send=send,
        )
        assert len(sent) == 1
        assert "взял заказ" in sent[0]
        assert "2:33" in sent[0]
        assert "Свободные сотрудники" in sent[0]
        assert "Ibodullaev Shoxijaxon" not in sent[0].split("Свободные сотрудники", 1)[1]
        done = dict(taken, status="completed")
        await process_snapshot(
            [done],
            seeded=True,
            db_exec=db_exec,
            db_fetchone=db_fetchone,
            fetch_task=fetch_task,
            send=send,
        )
        assert len(sent) == 2
        assert "закончил сборку" in sent[1]
        assert "B-7" in sent[1]
        await process_snapshot(
            [done],
            seeded=True,
            db_exec=db_exec,
            db_fetchone=db_fetchone,
            fetch_task=fetch_task,
            send=send,
        )
        assert len(sent) == 2

    asyncio.run(run())
    conn.close()


def test_daurbek_busy_means_pulat_not_free():
    cards = [
        {
            "uid": "a",
            "status": "inProgress",
            "worker": "Анваров Даврбек",
            "tsd": "А Даврбек",
        },
        {
            "uid": "b",
            "status": "queue",
            "worker": "",
            "tsd": "",
        },
    ]
    from employee_registry import CANONICAL_PULAT

    free = free_picker_names(cards)
    assert CANONICAL_PULAT not in free
    assert "Ravshanov Oxunjon" in free
    from employee_registry import CANONICAL_DILNOZA, CANONICAL_BEHZOD

    assert CANONICAL_DILNOZA in free
    from dmboard_watch import format_free_staff_block

    block = format_free_staff_block(free)
    assert "Оператор — Дилноза" in block
    assert "Оператор — Юнус" in block
    assert "Кладовщик — Шохжахон" in block
    assert "Кладовщик — Абдулло" in block
    assert "мест хранения" not in block
    assert "Контролёр — Муслимбек" in block
    assert "Сборщик — Охунжон" in block
    assert "Azatova" not in block
    assert "Ibodullaev" not in block
    assert "Ravshanov" not in block
    assert "Oxunjon" not in block
    assert "Проверяющий" not in block
    assert "Местач" not in block
    assert "Сборка —" not in block
    assert "Места хранения —" not in block
    assert "Проверка сборки" not in block
    assert "Вакансия" in block
    assert "Ganiev Behzod" not in block
    ziyo_free = free_picker_names(cards, extra_busy="Равшанов Зиёдулло")
    assert "Ravshanov Ziyodullo" not in ziyo_free
    from dmboard_watch import faceid_on_shift

    assert faceid_on_shift("keldi 08:01") is True
    assert faceid_on_shift("keldi 08:01 ketdi 18:02") is False
    assert faceid_on_shift("") is False
    only_ox = free_picker_names(
        cards, present={"Ravshanov Oxunjon", CANONICAL_BEHZOD}
    )
    assert "Ravshanov Oxunjon" in only_ox
    assert CANONICAL_DILNOZA not in only_ox
    assert CANONICAL_BEHZOD in only_ox


def test_sync_schet_tsd_writes_line_count():
    conn = sqlite3.connect(":memory:")
    conn.execute(
        """
        CREATE TABLE reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            day TEXT NOT NULL,
            period TEXT NOT NULL,
            tg_id INTEGER NOT NULL,
            employee TEXT NOT NULL,
            category TEXT NOT NULL,
            value INTEGER NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.commit()

    async def db_exec(q, p=()):
        conn.execute(q, p)
        conn.commit()

    async def db_fetchone(q, p=()):
        return conn.execute(q, p).fetchone()

    cards = parse_board(
        """
        <section class="column" data-status="completed">
          <a class="task" href="/tasks/aaa">
            <span class="task-number">00-1</span>
            <span class="task-line">Центральный склад · Счет+Расход. (МХ)2</span>
            <span class="task-meta">
              <span>126 стр.</span>
              <span>ТСД А Даврбек</span>
              <span>Анваров Даврбек</span>
              <span>Клиент</span>
            </span>
          </a>
          <a class="task" href="/tasks/bbb">
            <span class="task-number">00-2</span>
            <span class="task-line">Центральный склад · Перемещ. товаров (МХ)</span>
            <span class="task-meta">
              <span>12 стр.</span>
              <span>ТСД А Даврбек</span>
              <span>Анваров Даврбек</span>
            </span>
          </a>
        </section>
        """
    )

    async def run():
        await sync_schet_tsd_from_board(cards, db_exec=db_exec, db_fetchone=db_fetchone)

    asyncio.run(run())
    from employee_registry import CANONICAL_PULAT, PULAT_TG_ID

    row = conn.execute(
        "SELECT employee, value, tg_id FROM reports WHERE category='Счет ТСД'"
    ).fetchone()
    assert row is not None
    assert row[0] == CANONICAL_PULAT
    assert row[1] == 126
    assert int(row[2]) == PULAT_TG_ID
    leftover = conn.execute(
        "SELECT employee FROM reports WHERE employee='Anvarov Daurbek'"
    ).fetchall()
    assert leftover == []
    conn.close()


def test_sync_schet_tsd_keeps_stats_and_never_shrinks():
    conn = sqlite3.connect(":memory:")
    conn.execute(
        """
        CREATE TABLE reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            day TEXT NOT NULL,
            period TEXT NOT NULL,
            tg_id INTEGER NOT NULL,
            employee TEXT NOT NULL,
            category TEXT NOT NULL,
            value INTEGER NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.commit()

    async def db_exec(q, p=()):
        conn.execute(q, p)
        conn.commit()

    async def db_fetchone(q, p=()):
        return conn.execute(q, p).fetchone()

    async def run():
        await sync_schet_tsd_from_board(
            [],
            db_exec=db_exec,
            db_fetchone=db_fetchone,
            extra_totals={"Ravshnov Oxunjon": 127, "Анваров Даврбек": 9},
        )
        await sync_schet_tsd_from_board(
            [],
            db_exec=db_exec,
            db_fetchone=db_fetchone,
            extra_totals={"Ravshnov Oxunjon": 10},
        )

    asyncio.run(run())
    from employee_registry import CANONICAL_PULAT

    rows = {
        r[0]: int(r[1])
        for r in conn.execute(
            "SELECT employee, value FROM reports WHERE category='Счет ТСД'"
        )
    }
    assert rows[CANONICAL_PULAT] == 9
    ox = [k for k in rows if "Oxunjon" in k]
    assert ox, rows
    assert rows[ox[0]] == 127
    conn.close()
