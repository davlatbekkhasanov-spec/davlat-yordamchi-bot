"""Poll DMBoard and notify the yordamchi group on take / pick-complete."""

from __future__ import annotations

import asyncio
import logging
import os
from typing import Any, Awaitable, Callable
from urllib.parse import urlencode

import aiohttp
from aiogram import Bot

from datetime import datetime
from zoneinfo import ZoneInfo

from dmboard_parse import (
    document_line_count,
    format_document_lines,
    login_retry_seconds,
    parse_board,
    parse_executors,
    parse_login_fields,
    parse_login_flash,
    parse_operator_stats_csv,
    parse_task_spec,
    spec_assembly,
    spec_comment,
    spec_wait,
    sum_completed_schet_lines,
)
from employee_registry import (
    CANONICAL_YUNUS,
    CANONICAL_ASADBEK,
    CANONICAL_ABDULLO,
    CANONICAL_BEHZOD,
    CANONICAL_DAURBEK,
    CANONICAL_DAVRBEK,
    CANONICAL_DILNOZA,
    CANONICAL_DIYORBEK,
    CANONICAL_PULAT,
    CANONICAL_SHOXIJAXON,
    CANONICAL_SHUXRAT,
    DAURBEK_TG_ID,
    DIYORBEK_TG_ID,
    is_female_employee,
    resolve_employee_tg_id,
    tsd_credit_employee,
)
from metrics_import import period_key_for_day
from report_format import parse_faceid_summary

SCHET_TSD_CAT = "Счет ТСД"
SCHET_TEMPLATE = "Счет+Расход. (МХ)2"
TSD_ASSEMBLERS = (
    "Ravshanov Oxunjon",
    "Ravshanov Ziyodullo",
    CANONICAL_ASADBEK,
)
TSD_PICKERS = (
    *TSD_ASSEMBLERS,
    CANONICAL_SHOXIJAXON,
    CANONICAL_DAVRBEK,
    "Toxirov Muslimbek",
    CANONICAL_YUNUS,
    CANONICAL_SHUXRAT,
    CANONICAL_DILNOZA,
    CANONICAL_BEHZOD,
)
GIVEN_NAME_CYR = {
    "Ravshanov Oxunjon": "Охунжон",
    "Ravshanov Ziyodullo": "Зиёдулло",
    CANONICAL_ASADBEK: "Асадбек",
    CANONICAL_PULAT: "Асадбек",
    CANONICAL_SHOXIJAXON: "Шохжахон",
    CANONICAL_DAVRBEK: "Дарвбек",
    CANONICAL_ABDULLO: "Дарвбек",
    "Toxirov Muslimbek": "Муслимбек",
    CANONICAL_YUNUS: "Юнус",
    CANONICAL_SHUXRAT: "Шухрат",
    CANONICAL_DILNOZA: "Дилноза",
    CANONICAL_BEHZOD: "Вакансия",
    CANONICAL_DAURBEK: "Асадбек",
    CANONICAL_DIYORBEK: "Дарвбек",
}
FREE_LIST_LABELS = {
    "Ravshanov Oxunjon": "Сборщик — Охунжон",
    "Ravshanov Ziyodullo": "Сборщик — Зиёдулло",
    CANONICAL_ASADBEK: "Сборщик — Асадбек",
    CANONICAL_SHOXIJAXON: "Кладовщик — Шохжахон",
    CANONICAL_DAVRBEK: "Кладовщик — Дарвбек",
    "Toxirov Muslimbek": "Контролёр — Муслимбек",
    CANONICAL_YUNUS: "Оператор — Юнус",
    CANONICAL_SHUXRAT: "Оператор — Шухрат",
    CANONICAL_DILNOZA: "Оператор — Дилноза",
    CANONICAL_BEHZOD: "Вакансия",
}
TASHKENT = ZoneInfo("Asia/Tashkent")

SendFn = Callable[[str], Awaitable[Any]]
ExecFn = Callable[..., Awaitable[Any]]
FetchFn = Callable[..., Awaitable[Any]]

log = logging.getLogger("dmboard")

DMBOARD_BASE = os.getenv("DMBOARD_BASE", "https://dmboard.globuskans.uz").rstrip("/")
POLL_SEC = max(5, int(os.getenv("DMBOARD_POLL_SEC", "8") or "8"))

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS dmboard_watch (
    uid TEXT PRIMARY KEY,
    number TEXT,
    status TEXT NOT NULL,
    taken_sent INTEGER NOT NULL DEFAULT 0,
    done_sent INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
)
"""


def ensure_dmboard_schema(conn) -> None:
    conn.execute(SCHEMA_SQL)
    conn.commit()


class DmboardLoginError(RuntimeError):
    def __init__(self, message: str, retry_after: int) -> None:
        super().__init__(message)
        self.retry_after = max(30, int(retry_after))


class DmboardClient:
    def __init__(self, base: str, login: str, password: str) -> None:
        self.base = base.rstrip("/")
        self.login = login
        self.password = password
        self._session: aiohttp.ClientSession | None = None
        self._cookies: dict[str, str] = {}

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()
        self._session = None

    def _sess(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                cookie_jar=aiohttp.CookieJar(unsafe=True),
                timeout=aiohttp.ClientTimeout(total=25),
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                    ),
                    "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
                },
            )
        return self._session

    def _store_cookies(self, resp: aiohttp.ClientResponse) -> None:
        for raw in resp.headers.getall("Set-Cookie", []):
            pair = raw.split(";", 1)[0].strip()
            if "=" not in pair:
                continue
            name, value = pair.split("=", 1)
            self._cookies[name.strip()] = value.strip()

    def _auth_headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = dict(extra or {})
        if self._cookies:
            headers["Cookie"] = "; ".join(
                f"{name}={value}" for name, value in self._cookies.items()
            )
        return headers

    async def ensure_login(self) -> None:
        s = self._sess()
        self._cookies = {}
        async with s.get(f"{self.base}/login") as resp:
            html_text = await resp.text()
            self._store_cookies(resp)
        if 'name="password"' not in html_text and "csrf_token" not in html_text:
            return
        fields = parse_login_fields(html_text)
        payload = dict(fields)
        payload["login"] = self.login
        payload["password"] = self.password
        csrf = payload.get("csrf_token") or ""
        headers = self._auth_headers(
            {
                "Referer": f"{self.base}/login",
                "Origin": self.base,
                "Content-Type": "application/x-www-form-urlencoded",
            }
        )
        if csrf:
            headers["X-CSRF-Token"] = csrf
        async with s.post(
            f"{self.base}/login",
            data=payload,
            allow_redirects=False,
            headers=headers,
        ) as resp:
            self._store_cookies(resp)
            if resp.status in (301, 302, 303, 307, 308):
                nxt = resp.headers.get("Location") or "/"
                if nxt.startswith("/"):
                    nxt = f"{self.base}{nxt}"
                async with s.get(nxt, headers=self._auth_headers()) as landed:
                    self._store_cookies(landed)
                    body = await landed.text()
                    status = landed.status
            else:
                body = await resp.text()
                status = resp.status
            flash = parse_login_flash(body)
            if status >= 400 or (
                'name="password"' in body and "csrf_token" in body and "Войти" in body
            ):
                wait = login_retry_seconds(flash, status if status >= 400 else 401)
                raise DmboardLoginError(
                    flash or f"DMBoard login HTTP {status}",
                    retry_after=wait,
                )

    async def fetch_board(self) -> str:
        s = self._sess()
        async with s.get(
            f"{self.base}/fragments/board", headers=self._auth_headers()
        ) as resp:
            text = await resp.text()
            self._store_cookies(resp)
            if resp.status in (401, 403) or 'name="password"' in text:
                await self.ensure_login()
                async with s.get(
                    f"{self.base}/fragments/board", headers=self._auth_headers()
                ) as resp2:
                    self._store_cookies(resp2)
                    if resp2.status >= 400:
                        raise RuntimeError(f"DMBoard board HTTP {resp2.status}")
                    return await resp2.text()
            if resp.status >= 400:
                raise RuntimeError(f"DMBoard board HTTP {resp.status}")
            return text

    async def fetch_task(self, uid: str) -> str:
        s = self._sess()
        async with s.get(
            f"{self.base}/tasks/{uid}", headers=self._auth_headers()
        ) as resp:
            self._store_cookies(resp)
            if resp.status in (401, 403):
                await self.ensure_login()
                async with s.get(
                    f"{self.base}/tasks/{uid}", headers=self._auth_headers()
                ) as resp2:
                    self._store_cookies(resp2)
                    return await resp2.text()
            return await resp.text()

    async def fetch_operator_stats(self, day_iso: str, template: str = SCHET_TEMPLATE) -> str:
        s = self._sess()
        query = urlencode(
            {
                "dataset": "by_operator",
                "from": day_iso,
                "to": day_iso,
                "template": template,
                "attr": "register",
            }
        )
        url = f"{self.base}/statistics/export.csv?{query}"
        async with s.get(url, headers=self._auth_headers()) as resp:
            text = await resp.text()
            self._store_cookies(resp)
            if resp.status in (401, 403) or 'name="password"' in text:
                await self.ensure_login()
                async with s.get(url, headers=self._auth_headers()) as resp2:
                    self._store_cookies(resp2)
                    if resp2.status >= 400:
                        raise RuntimeError(f"DMBoard stats HTTP {resp2.status}")
                    return await resp2.text()
            if resp.status >= 400:
                raise RuntimeError(f"DMBoard stats HTTP {resp.status}")
            return text


def _esc(value: str) -> str:
    import html as html_mod

    return html_mod.escape(value or "", quote=False)


def _display_worker(raw: str) -> str:
    return tsd_credit_employee(raw) or raw or "—"


def _given_name(raw: str) -> str:
    canon = _display_worker(raw)
    if canon in GIVEN_NAME_CYR:
        return GIVEN_NAME_CYR[canon]
    parts = [p for p in canon.replace("_", " ").split() if p]
    return parts[-1] if parts else canon


def in_progress_picker_names(cards: list[dict[str, Any]]) -> set[str]:
    busy: set[str] = set()
    for card in cards:
        if card.get("status") != "inProgress":
            continue
        raw = str(card.get("worker") or card.get("tsd") or "").strip()
        if not raw:
            maybe = str(card.get("counterparty") or "").strip()
            if maybe:
                credited = _display_worker(maybe)
                if credited in TSD_PICKERS:
                    raw = maybe
        if not raw:
            continue
        busy.add(_display_worker(raw))
    return busy


def faceid_on_shift(summary: str) -> bool:
    face = parse_faceid_summary(summary)
    if not face.keldi or face.keldi in ("—", "-"):
        return False
    if face.ketdi and face.ketdi not in ("—", "-"):
        return False
    return True


def _faceid_tg_ids(name: str) -> set[int]:
    ids: set[int] = set()
    tid = resolve_employee_tg_id(name)
    if tid:
        ids.add(int(tid))
    if name == CANONICAL_PULAT:
        ids.add(int(DAURBEK_TG_ID))
    if name == CANONICAL_ABDULLO:
        ids.add(int(DIYORBEK_TG_ID))
    return ids


async def faceid_present_names() -> set[str]:
    from cross_bot_hub import fetch_latest_by_bot

    day_iso = datetime.now(TASHKENT).date().isoformat()
    present = {CANONICAL_BEHZOD}
    for name in TSD_PICKERS:
        if name == CANONICAL_BEHZOD:
            continue
        tgs = _faceid_tg_ids(name)
        if not tgs:
            continue
        on_shift = False
        for tid in tgs:
            try:
                events = await fetch_latest_by_bot(tid, day_iso)
            except Exception:
                log.exception("Face ID lookup failed for %s tg=%s", name, tid)
                continue
            if faceid_on_shift(events.get("faceid") or ""):
                on_shift = True
                break
        if on_shift:
            present.add(name)
    return present


def free_picker_names(
    cards: list[dict[str, Any]],
    extra_busy: str = "",
    present: set[str] | None = None,
) -> list[str]:
    busy = in_progress_picker_names(cards)
    if extra_busy:
        busy.add(_display_worker(extra_busy))
    names = [name for name in TSD_PICKERS if name not in busy]
    if present is not None:
        names = [name for name in names if name in present]
    return names


def format_free_staff_block(names: list[str]) -> str:
    if not names:
        return "👥 <b>Свободные сотрудники:</b> нет"
    lines = "\n".join(
        f"• {_esc(FREE_LIST_LABELS.get(name, name))}" for name in names
    )
    return f"👥 <b>Свободные сотрудники:</b>\n{lines}"


def format_taken_message(
    card: dict[str, Any],
    spec: dict[str, str],
    worker: str,
    free_names: list[str] | None = None,
) -> str:
    name = _display_worker(worker)
    shown = _given_name(name)
    female = is_female_employee(name=name)
    verb = "взяла заказ" if female else "взял заказ"
    wait = spec_wait(spec) or "—"
    party = card.get("counterparty") or spec.get("Контрагент") or "—"
    if party and _display_worker(party) == name:
        party = spec.get("Контрагент") or "—"
    tmpl = card.get("template") or spec.get("Шаблон") or ""
    lines = format_document_lines(card, spec)
    number = card.get("number") or "—"
    bits = [
        f"📥 <b>{_esc(shown)} {verb}</b>",
        f"📄 <code>{_esc(number)}</code>",
    ]
    if tmpl:
        bits.append(f"🏷 {_esc(tmpl)}")
    bits.append(f"🏪 {_esc(party)}")
    bits.append(f"⏱ Взял через <b>{_esc(wait)}</b>" if not female else f"⏱ Взяла через <b>{_esc(wait)}</b>")
    if lines:
        bits.append(f"📦 {_esc(lines)}")
    if free_names is not None:
        bits.append(format_free_staff_block(free_names))
    return "\n".join(bits)


def format_done_message(card: dict[str, Any], spec: dict[str, str], worker: str) -> str:
    name = _display_worker(worker)
    shown = _given_name(name)
    female = is_female_employee(name=name)
    verb = "закончила сборку" if female else "закончил сборку"
    assembly = spec_assembly(spec) or "—"
    comment = spec_comment(spec) or "—"
    party = card.get("counterparty") or spec.get("Контрагент") or "—"
    tmpl = card.get("template") or spec.get("Шаблон") or ""
    lines = format_document_lines(card, spec)
    number = card.get("number") or "—"
    bits = [
        f"🏁 <b>{_esc(shown)} {verb}</b>",
        f"📄 <code>{_esc(number)}</code>",
    ]
    if tmpl:
        bits.append(f"🏷 {_esc(tmpl)}")
    bits.append(f"🏪 {_esc(party)}")
    bits.append(f"⏱ Сборка: <b>{_esc(assembly)}</b>")
    if lines:
        bits.append(f"📦 {_esc(lines)}")
    bits.append(f"💬 Комментарий (места): <b>{_esc(comment)}</b>")
    return "\n".join(bits)


def _pick_worker(card: dict[str, Any], spec: dict[str, str], html_text: str) -> str:
    names = parse_executors(html_text)
    if names:
        return names[0]
    if card.get("worker"):
        return str(card["worker"])
    tsd = card.get("tsd") or spec.get("ТСД") or ""
    if tsd:
        return str(tsd)
    party = str(card.get("counterparty") or "")
    if party and _display_worker(party) in TSD_PICKERS:
        return party
    return ""


async def _row(db_fetchone: FetchFn, uid: str):
    return await db_fetchone(
        "SELECT uid, status, taken_sent, done_sent FROM dmboard_watch WHERE uid=?",
        (uid,),
    )


async def _upsert(
    db_exec: ExecFn,
    uid: str,
    number: str,
    status: str,
    taken_sent: int,
    done_sent: int,
) -> None:
    await db_exec(
        """
        INSERT INTO dmboard_watch(uid, number, status, taken_sent, done_sent, updated_at)
        VALUES (?, ?, ?, ?, ?, datetime('now'))
        ON CONFLICT(uid) DO UPDATE SET
            number=excluded.number,
            status=excluded.status,
            taken_sent=excluded.taken_sent,
            done_sent=excluded.done_sent,
            updated_at=datetime('now')
        """,
        (uid, number, status, taken_sent, done_sent),
    )


async def process_snapshot(
    cards: list[dict[str, Any]],
    *,
    seeded: bool,
    db_exec: ExecFn,
    db_fetchone: FetchFn,
    fetch_task: Callable[[str], Awaitable[str]],
    send: SendFn,
) -> bool:
    """Apply one board snapshot. Returns True after the first seed pass."""
    if not seeded:
        for card in cards:
            await _upsert(
                db_exec,
                card["uid"],
                card.get("number") or "",
                card["status"],
                1 if card["status"] in ("inProgress", "completed") else 0,
                1 if card["status"] == "completed" else 0,
            )
        log.info("DMBoard seed: %s tasks remembered, no backlog flood", len(cards))
        return True

    present: set[str] | None
    try:
        present = await faceid_present_names()
    except Exception:
        log.exception("Face ID present list failed")
        present = None

    for card in cards:
        uid = card["uid"]
        status = card["status"]
        prev = await _row(db_fetchone, uid)
        taken_sent = int(prev[2]) if prev else 0
        done_sent = int(prev[3]) if prev else 0
        prev_status = prev[1] if prev else None

        need_taken = status in ("inProgress", "completed") and not taken_sent
        need_done = status == "completed" and not done_sent
        spec: dict[str, str] = {}
        html_text = ""
        if need_taken or need_done:
            try:
                html_text = await fetch_task(uid)
                spec = parse_task_spec(html_text)
                if need_taken and document_line_count(card, spec) <= 1:
                    await asyncio.sleep(2)
                    html_text = await fetch_task(uid)
                    spec = parse_task_spec(html_text)
            except Exception:
                log.exception("DMBoard task %s fetch failed", uid)
        worker = _pick_worker(card, spec, html_text)

        if need_taken:
            await send(
                format_taken_message(
                    card,
                    spec,
                    worker,
                    free_names=free_picker_names(
                        cards, extra_busy=worker, present=present
                    ),
                )
            )
            taken_sent = 1
        if need_done:
            await send(format_done_message(card, spec, worker))
            done_sent = 1

        if prev is None or prev_status != status or need_taken or need_done:
            await _upsert(
                db_exec,
                uid,
                card.get("number") or "",
                status,
                taken_sent,
                done_sent,
            )
    return True


async def sync_schet_tsd_from_board(
    cards: list[dict[str, Any]],
    *,
    db_exec: ExecFn,
    db_fetchone: FetchFn,
    extra_totals: dict[str, int] | None = None,
) -> None:
    """Write today's closed Счет+Расход line counts into reports «Счет ТСД»."""
    day_iso = datetime.now(TASHKENT).date().isoformat()
    period = period_key_for_day(day_iso)
    now_iso = datetime.now(TASHKENT).isoformat(timespec="seconds")
    raw_totals = sum_completed_schet_lines(cards)
    for worker, n in (extra_totals or {}).items():
        raw_totals[worker] = max(int(raw_totals.get(worker) or 0), int(n))
    by_emp: dict[str, int] = {}
    for worker, n in raw_totals.items():
        emp = tsd_credit_employee(worker)
        by_emp[emp] = by_emp.get(emp, 0) + n
    for standin in (CANONICAL_DAURBEK, CANONICAL_DIYORBEK):
        await db_exec(
            "DELETE FROM reports WHERE day=? AND employee=? AND category=?",
            (day_iso, standin, SCHET_TSD_CAT),
        )
    for emp, lines in by_emp.items():
        tg_id = resolve_employee_tg_id(emp)
        if not tg_id:
            log.warning("Счет ТСД: no tg_id for %s (%s стр.)", emp, lines)
            continue
        prev = await db_fetchone(
            "SELECT value FROM reports WHERE day=? AND employee=? AND category=? ORDER BY id DESC LIMIT 1",
            (day_iso, emp, SCHET_TSD_CAT),
        )
        prev_n = int(prev[0] or 0) if prev else 0
        lines = max(int(lines), prev_n)
        if prev_n == int(lines):
            continue
        await db_exec(
            "DELETE FROM reports WHERE day=? AND employee=? AND category=?",
            (day_iso, emp, SCHET_TSD_CAT),
        )
        if lines <= 0:
            continue
        await db_exec(
            """
            INSERT INTO reports(day, period, tg_id, employee, category, value, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (day_iso, period, int(tg_id), emp, SCHET_TSD_CAT, int(lines), now_iso),
        )
        log.info("Счет ТСД %s %s = %s стр.", day_iso, emp, lines)


async def start_dmboard_watcher(
    bot: Bot,
    db_exec: ExecFn,
    db_fetchone: FetchFn,
    group_id: int,
) -> None:
    import asyncio

    login = (os.getenv("DMBOARD_LOGIN") or "").strip()
    password = (os.getenv("DMBOARD_PASSWORD") or "").strip()
    enabled = (os.getenv("DMBOARD_ENABLED") or "1").strip() not in ("0", "false", "no")
    log.info(
        "DMBoard watcher start enabled=%s login=%s base=%s",
        enabled,
        bool(login),
        DMBOARD_BASE,
    )
    if not enabled or not login or not password:
        log.info("DMBoard watcher off (set DMBOARD_LOGIN and DMBOARD_PASSWORD)")
        return

    client = DmboardClient(DMBOARD_BASE, login, password)

    async def send(text: str) -> None:
        await bot.send_message(group_id, text, parse_mode="HTML", disable_web_page_preview=True)

    seeded = False
    logged_in = False
    try:
        while True:
            wait = POLL_SEC
            try:
                if not logged_in:
                    await client.ensure_login()
                    logged_in = True
                    log.info("DMBoard login ok, poll every %ss", POLL_SEC)
                html_text = await client.fetch_board()
                cards = parse_board(html_text)
                seeded = await process_snapshot(
                    cards,
                    seeded=seeded,
                    db_exec=db_exec,
                    db_fetchone=db_fetchone,
                    fetch_task=client.fetch_task,
                    send=send,
                )
                stats_totals: dict[str, int] = {}
                try:
                    day_iso = datetime.now(TASHKENT).date().isoformat()
                    csv_text = await client.fetch_operator_stats(day_iso)
                    stats_totals = parse_operator_stats_csv(csv_text)
                except Exception:
                    log.exception("DMBoard statistics CSV failed")
                await sync_schet_tsd_from_board(
                    cards,
                    db_exec=db_exec,
                    db_fetchone=db_fetchone,
                    extra_totals=stats_totals,
                )
            except asyncio.CancelledError:
                raise
            except DmboardLoginError as exc:
                logged_in = False
                wait = exc.retry_after
                log.warning("DMBoard login failed: %s; wait %ss", exc, wait)
            except Exception:
                log.exception("DMBoard poll failed")
            await asyncio.sleep(wait)
    finally:
        await client.close()
