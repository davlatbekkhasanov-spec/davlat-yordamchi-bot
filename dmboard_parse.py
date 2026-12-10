"""Parse DMBoard HTML fragments (board columns + task spec)."""

from __future__ import annotations

import html
import re
from typing import Any

_SECTION_RE = re.compile(
    r'<section[^>]*\bdata-status="(queue|inProgress|completed)"[^>]*>(.*?)</section>',
    re.I | re.S,
)
_TASK_RE = re.compile(
    r'<a[^>]*\bhref="/tasks/([^"]+)"[^>]*>(.*?)</a>',
    re.I | re.S,
)
_NUMBER_RE = re.compile(
    r'<span[^>]*class="[^"]*\btask-number\b[^"]*"[^>]*>(.*?)</span>',
    re.I | re.S,
)
_LINE_RE = re.compile(
    r'<span[^>]*class="[^"]*\btask-line\b[^"]*"[^>]*>(.*?)</span>',
    re.I | re.S,
)
_SPAN_RE = re.compile(r"<span[^>]*>(.*?)</span>", re.I | re.S)
_DT_RE = re.compile(
    r"<dt>(.*?)</dt>\s*<dd[^>]*>(.*?)</dd>",
    re.I | re.S,
)
_INPUT_RE = re.compile(
    r"<input\b([^>]*)>",
    re.I | re.S,
)
_ATTR_RE = re.compile(r'([a-zA-Z_:][\w:.-]*)\s*=\s*"([^"]*)"', re.I)
_TAG_RE = re.compile(r"<[^>]+>")
_DASH = frozenset({"", "—", "–", "-", "нет", "no"})

_COMMENT_KEYS = (
    "комментарий",
    "комментарий документа",
    "примечание",
    "места",
    "места хранения",
    "ячейка",
    "ячейки",
    "comment",
)


def _plain(raw: str) -> str:
    text = html.unescape(_TAG_RE.sub(" ", raw or ""))
    return " ".join(text.split()).strip()


def _blank(value: str | None) -> str:
    text = (value or "").strip()
    if text.lower() in _DASH:
        return ""
    return text


_FLASH_RE = re.compile(
    r'class="[^"]*flash[^"]*"[^>]*>(.*?)</(?:div|p|span)>',
    re.I | re.S,
)
_LOCK_MIN_RE = re.compile(r"через\s+(\d+)\s*мин", re.I)


def parse_login_fields(html_text: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for m in _INPUT_RE.finditer(html_text or ""):
        attrs = {a.lower(): v for a, v in _ATTR_RE.findall(m.group(1))}
        name = attrs.get("name")
        if not name:
            continue
        fields[name] = attrs.get("value", "")
    return fields


def parse_login_flash(html_text: str) -> str:
    m = _FLASH_RE.search(html_text or "")
    return _plain(m.group(1)) if m else ""


def login_retry_seconds(flash: str, status: int) -> int:
    if not flash and status < 400:
        return 0
    m = _LOCK_MIN_RE.search(flash or "")
    if m:
        return max(60, int(m.group(1)) * 60 + 30)
    if "заблок" in (flash or "").lower():
        return 15 * 60
    if status in (401, 403):
        return 5 * 60
    return 60


def parse_board(html_text: str) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
    for sec in _SECTION_RE.finditer(html_text or ""):
        status = sec.group(1)
        body = sec.group(2)
        for card in _TASK_RE.finditer(body):
            uid = card.group(1).strip()
            inner = card.group(2)
            number_m = _NUMBER_RE.search(inner)
            line_m = _LINE_RE.search(inner)
            number = _plain(number_m.group(1)) if number_m else ""
            warehouse, template = "", ""
            if line_m:
                parts = [p.strip() for p in _plain(line_m.group(1)).split("·")]
                if parts:
                    warehouse = parts[0]
                if len(parts) > 1:
                    template = " · ".join(parts[1:])
            lines, tsd, worker, counterparty = _parse_meta(inner, status=status)
            tasks.append(
                {
                    "uid": uid,
                    "status": status,
                    "number": number,
                    "warehouse": warehouse,
                    "template": template,
                    "lines": lines,
                    "tsd": tsd,
                    "worker": worker,
                    "counterparty": counterparty,
                }
            )
    return tasks


def _is_staff_name(name: str) -> bool:
    from employee_registry import TG_EMPLOYEE, tsd_credit_employee

    cred = tsd_credit_employee(name)
    return bool(cred) and cred in set(TG_EMPLOYEE.values())


def _parse_meta(inner: str, status: str = "") -> tuple[str, str, str, str]:
    meta_m = re.search(
        r'<span class="task-meta">(.*)',
        inner,
        re.I | re.S,
    )
    chunk = meta_m.group(1) if meta_m else inner
    spans = [_plain(s) for s in _SPAN_RE.findall(chunk)]
    spans = [s for s in spans if s]
    lines = tsd = worker = counterparty = ""
    rest: list[str] = []
    for s in spans:
        if re.match(r"^\d+\s*стр", s, re.I):
            lines = s
        elif s.upper().startswith("ТСД"):
            tsd = s[3:].strip()
        else:
            rest.append(s)
    if rest:
        if len(rest) == 1:
            # Queue: client. inProgress with only a person name: the picker.
            if status in ("inProgress", "completed") and _is_staff_name(rest[0]):
                worker = rest[0]
            else:
                counterparty = rest[0]
        else:
            worker = rest[0]
            counterparty = rest[-1]
    return lines, tsd, worker, counterparty


def parse_task_spec(html_text: str) -> dict[str, str]:
    spec: dict[str, str] = {}
    for m in _DT_RE.finditer(html_text or ""):
        key = _plain(m.group(1))
        val = _blank(_plain(m.group(2)))
        if key:
            spec[key] = val
    return spec


def spec_comment(spec: dict[str, str]) -> str:
    by_key = {k.strip().lower(): v for k, v in spec.items()}
    for name in _COMMENT_KEYS:
        if by_key.get(name):
            return by_key[name]
    return ""


def spec_wait(spec: dict[str, str]) -> str:
    return spec.get("Ожидание в очереди", "") or spec.get("Ожидание", "")


def spec_assembly(spec: dict[str, str]) -> str:
    return spec.get("Время сборки", "")


def parse_line_count(lines: str) -> int:
    m = re.search(r"(\d+)", lines or "")
    return int(m.group(1)) if m else 0


def document_line_count(card: dict[str, Any], spec: dict[str, str] | None = None) -> int:
    """Document size, not 'picked so far' on the board card."""
    spec = spec or {}
    return max(
        parse_line_count(str(card.get("lines") or "")),
        parse_line_count(str(spec.get("Строк всего") or "")),
        parse_line_count(str(spec.get("Строк отбора") or "")),
        parse_line_count(str(spec.get("Строк приёмки") or "")),
    )


def format_document_lines(card: dict[str, Any], spec: dict[str, str] | None = None) -> str:
    n = document_line_count(card, spec)
    if n > 0:
        return f"{n} стр."
    return str(card.get("lines") or "").strip()


def is_schet_tsd_template(template: str) -> bool:
    t = (template or "").lower().replace("ё", "е")
    return "счет" in t


def parse_operator_stats_csv(text: str) -> dict[str, int]:
    """Исполнитель → Строк from DMBoard statistics export (by_operator)."""
    totals: dict[str, int] = {}
    lines = (text or "").replace("\ufeff", "").splitlines()
    header_i = -1
    cols: list[str] = []
    for i, line in enumerate(lines):
        parts = [p.strip() for p in line.split(";")]
        if parts and parts[0] == "Исполнитель" and "Строк" in parts:
            header_i = i
            cols = parts
            break
    if header_i < 0 or "Строк" not in cols:
        return totals
    strok_i = cols.index("Строк")
    for line in lines[header_i + 1 :]:
        parts = [p.strip() for p in line.split(";")]
        if len(parts) <= strok_i or not parts[0]:
            continue
        raw = parts[strok_i].replace(" ", "").replace("\xa0", "")
        raw = raw.replace(",", ".")
        try:
            n = int(float(raw))
        except ValueError:
            continue
        if n <= 0:
            continue
        name = parts[0]
        totals[name] = totals.get(name, 0) + n
    return totals


def sum_completed_schet_lines(cards: list[dict[str, Any]]) -> dict[str, int]:
    """Closed Счет+Расход line counts per raw worker name on the board."""
    totals: dict[str, int] = {}
    for card in cards:
        if card.get("status") != "completed":
            continue
        if not is_schet_tsd_template(str(card.get("template") or "")):
            continue
        worker = (card.get("worker") or "").strip()
        if not worker:
            continue
        n = parse_line_count(str(card.get("lines") or ""))
        if n <= 0:
            continue
        totals[worker] = totals.get(worker, 0) + n
    return totals


def parse_executors(html_text: str) -> list[str]:
    names: list[str] = []
    table = re.search(
        r"<table[^>]*class=\"[^\"]*\bgrid\b[^\"]*\"[^>]*>(.*?)</table>",
        html_text or "",
        re.I | re.S,
    )
    if not table:
        return names
    for row in re.finditer(r"<tr[^>]*>(.*?)</tr>", table.group(1), re.I | re.S):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", row.group(1), re.I | re.S)
        if not cells:
            continue
        name = _plain(re.sub(r"<span[^>]*>.*?</span>", " ", cells[0], flags=re.I | re.S))
        if name:
            names.append(name)
    return names
