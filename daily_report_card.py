"""Kunlik yakuniy hisobot — referens dizayn."""

from __future__ import annotations

import math
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from cross_bot_hub import BOT_LABELS, fetch_merged_latest_by_bot
from employee_tg_map import tg_ids_for_employee
from report_summary import build_summary_text as _build_summary_text
from report_format import (
    CategoryRow,
    FaceIdFrame,
    build_compare_rows,
    parse_faceid_summary,
    pick_weakest_category,
)

W, H = 1520, 2280
M = 24
FONT_DIR = Path(__file__).resolve().parent / "assets" / "fonts"

BOT_ORDER = (
    "omborga", "ombor", "yuk", "sklad", "mesta", "inventarizatsiya",
    "martekovka", "navbatchi", "ishxona", "faceid",
)
# Ballari kategoriya qatoriga — bot_total ga qo'shilmaydi
HUB_CATEGORY_BOT_KEYS = frozenset({"mesta", "inventarizatsiya", "prihod", "proverka", "martekovka"})
HUB_CATEGORY_MAP = {
    "mesta": "Места хр",
    "inventarizatsiya": "Пересчет товаров",
    "prihod": "Приход",
    "proverka": "Проверка сборки",
    "martekovka": "Маркеровка",
}
HUB_ONLY_CATEGORIES = frozenset(
    {"Места хр", "Пересчет товаров", "Приход", "Проверка сборки", "Маркеровка"}
)
BOT_BADGE = {
    "omborga": ("OM", (0, 175, 210)),
    "ombor": ("OX", (255, 130, 45)),
    "yuk": ("YJ", (95, 195, 85)),
    "sklad": ("SN", (155, 110, 240)),
    "mesta": ("MS", (120, 200, 160)),
    "inventarizatsiya": ("IN", (90, 170, 230)),
    "navbatchi": ("NV", (180, 140, 80)),
    "ishxona": ("IX", (240, 85, 110)),
    "faceid": ("FI", (255, 200, 60)),
    "martekovka": ("MK", (200, 120, 220)),
}

MESTA_NORM_MIN = 3
INV_NORM_MIN = 2
PRIHOD_NORM_MIN = 3
PROVERKA_NORM_MIN = 2
MARTEKOVKA_NORM_SEC = 20

# Ranglar (referens)
BG = (7, 12, 32)
PANEL = (12, 22, 48)
PANEL2 = (16, 28, 58)
TEAL = (0, 168, 188)
TEAL_D = (0, 118, 138)
ACCENT = (65, 225, 195)
GOLD = (255, 200, 70)
WHITE = (248, 250, 255)
MUTED = (125, 142, 172)
GREEN = (55, 235, 145)
ORANGE = (255, 160, 55)
TRACK = (28, 42, 68)


@dataclass
class BotRow:
    key: str
    label: str
    summary: str
    score: int
    metrics: list[tuple[str, str]]


@dataclass
class LeaderRow:
    rank: int
    name: str
    score: int
    work_time: str
    pct: int


@dataclass
class DailyReportCardData:
    day_iso: str
    employee: str
    period: str
    categories: list[CategoryRow] = field(default_factory=list)
    best_cat: str = ""
    best_add: int = 0
    overall_text: str = ""
    bots: list[BotRow] = field(default_factory=list)
    hub_events: dict[str, str] = field(default_factory=dict)
    cat_total: int = 0
    bot_total: int = 0
    grand_total: int = 0
    adj_total: int = 0
    total_work: str = "00:00:00"
    period_sum: int = 0
    rank: int = 0
    rank_total: int = 0
    leaders: list[LeaderRow] = field(default_factory=list)
    work_log: list[tuple[str, str]] = field(default_factory=list)
    summary_text: str = ""
    recommendation_text: str = ""
    work_ish_time: str = "00:00"
    work_dam_time: str = "00:00"
    footer_date: str = ""
    weak_cat: str = ""
    weak_add: int = 0
    compare_rows: list = field(default_factory=list)
    face: FaceIdFrame = field(default_factory=FaceIdFrame)


def _load_fonts():
    reg = next((p for p in [
        FONT_DIR / "NotoSans-Regular.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("C:/Windows/Fonts/arial.ttf"),
    ] if p.is_file()), None)
    bold = next((p for p in [
        FONT_DIR / "NotoSans-Bold.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("C:/Windows/Fonts/arialbd.ttf"),
    ] if p.is_file()), None)
    if not reg or not bold:
        d = ImageFont.load_default()
        return d, d, d, d, d, d
    return (
        ImageFont.truetype(str(bold), 36),
        ImageFont.truetype(str(bold), 52),
        ImageFont.truetype(str(bold), 22),
        ImageFont.truetype(str(bold), 18),
        ImageFont.truetype(str(reg), 16),
        ImageFont.truetype(str(reg), 13),
    )


def _truncate(text: str, n: int = 36) -> str:
    t = str(text or "").strip()
    return t if len(t) <= n else t[: n - 1] + "…"


def _parse_yuk_work_seconds(text: str) -> int:
    """Yuk bot formatlari: soniya, daq:son, soat daq."""
    sl = (text or "").lower()
    m = re.search(r"ish\s+vaqti\s+(\d+)\s*soniya", sl)
    if m:
        return int(m.group(1))
    m = re.search(r"ish\s+vaqti\s+(\d+)\s*soat\s+(\d+)\s*daq", sl)
    if m:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60
    m = re.search(r"ish\s+vaqti\s+(\d+):(\d{2}):(\d{2})", sl)
    if m:
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
    m = re.search(r"ish\s+vaqti\s+(\d+):(\d{2})(?!\d)", sl)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2))
    return _parse_hms(text)


def _parse_hms(text: str) -> int:
    from time_display import parse_duration_text

    return parse_duration_text(text or "")


def _parse_ombor_duration(text: str) -> int:
    """'1 soat 38 daqiqa 27 soniya' yoki '5907 soniya'."""
    sl = (text or "").lower()
    m = re.search(r"ish\s+vaqti\s+(\d+)\s*soniya", sl)
    if m:
        return int(m.group(1))
    total = 0
    h = re.search(r"(\d+)\s*soat", sl)
    daq = re.search(r"(\d+)\s*daqiqa", sl)
    son = re.search(r"(\d+)\s*soniya", sl)
    if h:
        total += int(h.group(1)) * 3600
    if daq:
        total += int(daq.group(1)) * 60
    if son:
        total += int(son.group(1))
    return total


_MAX_DAILY_WORK_SEC = 12 * 3600


def _cap_daily_work(seconds: int) -> int:
    """Kunlik ish vaqti 12 soatdan oshmasin (noto'g'ri format himoyasi)."""
    sec = max(0, int(seconds))
    if sec > _MAX_DAILY_WORK_SEC:
        return _MAX_DAILY_WORK_SEC
    return sec


def _parse_omborga_time(token: str) -> int:
    from time_display import parse_colon_token, parse_duration_text

    sec = parse_colon_token((token or "").strip())
    if sec:
        return _cap_daily_work(sec)
    return _cap_daily_work(parse_duration_text(token or ""))


def _fmt_hms(seconds: int) -> str:
    from time_display import fmt_duration_hms

    return fmt_duration_hms(seconds)


def _fmt_short(seconds: int) -> str:
    from time_display import fmt_duration

    return fmt_duration(seconds)


def _fmt_clock(seconds: int) -> str:
    from time_display import fmt_duration

    return fmt_duration(seconds)


def _fmt_work_duration(seconds: int) -> str:
    from time_display import fmt_duration

    return fmt_duration(seconds)


def _ceil_minutes(seconds: int) -> int:
    """Soniya → daqiqa (yuqoriga yaxlitlash). 0 soniya → 0 daqiqa."""
    sec = max(0, int(seconds))
    if not sec:
        return 0
    return int(math.ceil(sec / 60))


def _hub_session_times(summary: str) -> tuple[int, int, int, int]:
    """poz, ish_sec, dam_sec, tejash_sec — mesta/inventarizatsiya hub."""
    sl = (summary or "").lower()
    poz_m = re.search(r"poz\s*(\d+)", sl)
    poz = int(poz_m.group(1)) if poz_m else 0
    ish_m = re.search(r"ish\s+([^,]+)", sl)
    work_sec = _cap_daily_work(_parse_hms(ish_m.group(1).strip()) if ish_m else 0)
    dam_m = re.search(r"dam\s+([^,]+)", sl)
    pause_sec = _cap_daily_work(_parse_hms(dam_m.group(1).strip()) if dam_m else 0)
    tej_m = re.search(r"tejash\s+([^,]+)", sl)
    saved_sec = _cap_daily_work(_parse_hms(tej_m.group(1).strip()) if tej_m else 0)
    return poz, work_sec, pause_sec, saved_sec


def hub_teje_bonus(poz: int, work_sec: int, pause_sec: int, norm_min: int) -> int:
    """Mesta/Inventarizatsiya botidagi kabi tejash bonusi (poz×norm − ish − dam)."""
    if poz <= 0:
        return 0
    work_min = work_sec / 60.0
    pause_min = pause_sec / 60.0
    saved_min = max(0.0, poz * norm_min - work_min - pause_min)
    return int(saved_min // norm_min)


def _mesta_scoring(summary: str) -> tuple[int, int, int, int]:
    """(poz, work_sec, saved_sec, points) — points = poz + bonus(ish/dam bo'yicha)."""
    poz, work_sec, pause_sec, saved_sec = _hub_session_times(summary)
    if not poz and not work_sec:
        return 0, work_sec, 0, 0
    if not saved_sec and poz:
        saved_sec = max(
            0,
            int((poz * MESTA_NORM_MIN - work_sec / 60.0 - pause_sec / 60.0) * 60),
        )
    bonus_pts = hub_teje_bonus(poz, work_sec, pause_sec, MESTA_NORM_MIN)
    return poz, work_sec, saved_sec, (poz + bonus_pts)


def _inventarizatsiya_scoring(summary: str) -> tuple[int, int, int, int]:
    """(poz, work_sec, saved_sec, points) — points = poz + bonus(ish/dam bo'yicha)."""
    poz, work_sec, pause_sec, saved_sec = _hub_session_times(summary)
    if not poz and not work_sec:
        return 0, work_sec, 0, 0
    if not saved_sec and poz:
        saved_sec = max(
            0,
            int((poz * INV_NORM_MIN - work_sec / 60.0 - pause_sec / 60.0) * 60),
        )
    bonus_pts = hub_teje_bonus(poz, work_sec, pause_sec, INV_NORM_MIN)
    return poz, work_sec, saved_sec, (poz + bonus_pts)


def _prihod_scoring(summary: str) -> tuple[int, int, int, int]:
    """(poz, work_sec, saved_sec, points) — Hisobchi Prihod, 1 poz = 3 daq."""
    poz, work_sec, pause_sec, saved_sec = _hub_session_times(summary)
    if not poz and not work_sec:
        return 0, work_sec, 0, 0
    if not saved_sec and poz:
        saved_sec = max(
            0,
            int((poz * PRIHOD_NORM_MIN - work_sec / 60.0 - pause_sec / 60.0) * 60),
        )
    bonus_pts = hub_teje_bonus(poz, work_sec, pause_sec, PRIHOD_NORM_MIN)
    return poz, work_sec, saved_sec, (poz + bonus_pts)


def _proverka_scoring(summary: str) -> tuple[int, int, int, int]:
    """(poz, work_sec, saved_sec, points) — Hisobchi Проверка сборки, 1 poz = 2 daq."""
    poz, work_sec, pause_sec, saved_sec = _hub_session_times(summary)
    if not poz and not work_sec:
        return 0, work_sec, 0, 0
    if not saved_sec and poz:
        saved_sec = max(
            0,
            int((poz * PROVERKA_NORM_MIN - work_sec / 60.0 - pause_sec / 60.0) * 60),
        )
    bonus_pts = hub_teje_bonus(poz, work_sec, pause_sec, PROVERKA_NORM_MIN)
    return poz, work_sec, saved_sec, (poz + bonus_pts)


def score_bot_summary(key: str, summary: str) -> tuple[int, int]:
    """
    Ochko qoidalari (kelishilgan):
    omborga: reys×2 + ceil(ish_daq)/2; dam=0
    ombor: ceil(ish_daq)×1
    yuk: ceil(ish_daq)/2
    sklad: sanaldi×2
    mesta: tejash÷3 (1 poz=3 daq norma; tez ishlasa ball)
    inventarizatsiya: tejash÷2 (1 poz=2 daq norma; tez ishlasa ball)
    prihod: tejash÷3 (1 poz=3 daq norma; Hisobchi bot)
    proverka: tejash÷2 (1 poz=2 daq norma; Hisobchi Проверка сборки)
    ishxona: ochiq shikoyat × (−40); bartaraf/rad = 0
    faceid: ball= qiymati to'g'ridan-to'g'ri (kech/qarz/bonus yig'indisi)
    navbatchi: ball= qiymati to'g'ridan-to'g'ri (navbatchilik hisoboti)
    """
    s = (summary or "").strip()
    if not s:
        return 0, 0
    sl = s.lower()
    if key == "omborga":
        reys = int(re.search(r"reys\s*(\d+)", sl).group(1)) if re.search(r"reys\s*(\d+)", sl) else 0
        ish_m = re.search(r"ish\s+([\d:]+)", sl)
        ish = _cap_daily_work(_parse_omborga_time(ish_m.group(1)) if ish_m else 0)
        if not reys and not ish:
            return 0, 0
        pts = reys * 2 + (_ceil_minutes(ish) // 2 if ish else 0)
        return pts, ish
    if key == "ombor":
        sec = _parse_ombor_duration(sl)
        if not sec:
            sec = _parse_hms(s)
        if not sec and re.search(r"(\d+)\s*son", sl):
            sec = int(re.search(r"(\d+)\s*son", sl).group(1))
        sec = _cap_daily_work(sec)
        mins = _ceil_minutes(sec)
        if not mins:
            return 0, 0
        return mins, sec
    if key == "yuk":
        sec = _parse_yuk_work_seconds(s)
        sec = _cap_daily_work(sec)
        mins = _ceil_minutes(sec)
        if not mins:
            return 0, 0
        return mins // 2, sec
    if key == "sklad":
        n = 0
        sm = re.search(r"sanaldi\s*(\d+)", sl)
        if sm:
            n = int(sm.group(1))
        if not n:
            sm = re.search(r"(\d+)\s*ta", sl)
            if sm and "sklad" in sl:
                n = int(sm.group(1))
        if not n:
            return 0, 0
        return n * 2, 0
    if key == "ishxona":
        om = re.search(r"ochiq\s*=\s*(\d+)", sl)
        if om:
            n = int(om.group(1))
            return (-40 * n, 0) if n else (0, 0)
        if any(
            x in sl
            for x in (
                "бартараф этилди",
                "bartaraf etildi",
                "рад этилди",
                "rad etildi",
            )
        ):
            return 0, 0
        if "shikoyat" in sl:
            return -40, 0
        return 0, 0
    if key == "faceid":
        ball_m = re.search(r"ball\s*[=:]?\s*([+-]?\d+)", sl)
        if ball_m:
            return int(ball_m.group(1)), 0
        return 0, 0
    if key == "navbatchi":
        ball_m = re.search(r"ball\s*[=:]?\s*([+-]?\d+)", sl)
        if ball_m:
            return int(ball_m.group(1)), 0
        return 0, 0
    if key == "mesta":
        poz, ish_sec, saved_sec, pts = _mesta_scoring(s)
        if not poz and not ish_sec:
            return 0, 0
        return pts, ish_sec
    if key == "inventarizatsiya":
        poz, ish_sec, saved_sec, pts = _inventarizatsiya_scoring(s)
        if not poz and not ish_sec:
            return 0, 0
        return pts, ish_sec
    if key == "prihod":
        poz, ish_sec, saved_sec, pts = _prihod_scoring(s)
        if not poz and not ish_sec:
            return 0, 0
        return pts, ish_sec
    if key == "proverka":
        poz, ish_sec, saved_sec, pts = _proverka_scoring(s)
        if not poz and not ish_sec:
            return 0, 0
        return pts, ish_sec
    if key == "martekovka":
        poz_m = re.search(r"poz\s*(\d+)", sl)
        poz = int(poz_m.group(1)) if poz_m else 0
        if not poz:
            jami_m = re.search(r"jami\s*(\d+)", sl)
            poz = int(jami_m.group(1)) if jami_m else 0
        ish_m = re.search(r"ish\s+([\d:]+)", sl)
        ish_sec = _parse_hms(ish_m.group(1)) if ish_m else 0
        if not poz:
            return 0, ish_sec
        norm_total = poz * MARTEKOVKA_NORM_SEC
        pts = poz if ish_sec <= norm_total else poz // 20
        return pts, ish_sec
    return 0, 0


def hub_category_points(events: dict[str, str]) -> dict[str, int]:
    """Kunlik hub xulosasidan kategoriya ballari."""
    out: dict[str, int] = {}
    for key, cat in HUB_CATEGORY_MAP.items():
        summary = (events.get(key) or "").strip()
        if not summary:
            continue
        pts, _ = score_bot_summary(key, summary)
        if pts > 0:
            out[cat] = pts
    return out


def _bot_metrics(key: str, summary: str, work_sec: int) -> list[tuple[str, str]]:
    s = summary or ""
    sl = s.lower()
    if not s:
        return [("Статус", "—")]
    if key == "omborga":
        reys = re.search(r"reys\s*(\d+)", sl)
        ish_m = re.search(r"ish\s+([\d:]+)", sl)
        dam_m = re.search(r"dam\s+([\d:]+)", sl)
        r = reys.group(1) if reys else "0"
        ish_sec = _parse_omborga_time(ish_m.group(1)) if ish_m else work_sec
        out = [
            ("reys", r),
            ("Время работы", _fmt_work_duration(ish_sec)),
            ("jami vaqt", _fmt_work_duration(work_sec)),
        ]
        if dam_m:
            dam_sec = _parse_omborga_time(dam_m.group(1))
            out.insert(2, ("dam", _fmt_work_duration(dam_sec)))
        return out
    if key == "ombor":
        return [("Время работы", _fmt_hms(work_sec)), ("сек", str(work_sec))]
    if key == "yuk":
        return [("Время работы", _fmt_short(work_sec))]
    if key == "sklad":
        return [("ma'lumot", _truncate(s, 28))]
    if key == "ishxona":
        return [("shikoyat", _truncate(s, 28))]
    if key == "faceid":
        ball_m = re.search(r"ball\s*[=:]?\s*([+-]?\d+)", sl)
        kech_m = re.search(r"kech\s*[=:]?\s*(\d+)", sl)
        qarz_m = re.search(r"qarz\s*[=:]?\s*(\d+)", sl)
        bonus_m = re.search(r"bonus\s*[=:]?\s*(\d+)", sl)
        out = [("ball", ball_m.group(1) if ball_m else "0")]
        if kech_m:
            out.append(("kech", f"-{kech_m.group(1)}"))
        if qarz_m:
            out.append(("qarz", f"-{qarz_m.group(1)}"))
        if bonus_m:
            out.append(("bonus", f"+{bonus_m.group(1)}"))
        return out
    if key == "mesta":
        poz, _, saved_sec, pts = _mesta_scoring(s)
        return [
            ("pozitsiya", str(poz)),
            ("Время работы", _fmt_work_duration(work_sec)),
            ("tejash", _fmt_work_duration(saved_sec)),
            ("kaizen bonus", str(max(0, pts - poz))),
        ]
    if key == "inventarizatsiya":
        poz, _, saved_sec, pts = _inventarizatsiya_scoring(s)
        return [
            ("pozitsiya", str(poz)),
            ("Время работы", _fmt_work_duration(work_sec)),
            ("tejash", _fmt_work_duration(saved_sec)),
            ("kaizen bonus", str(max(0, pts - poz))),
        ]
    if key == "prihod":
        poz, _, saved_sec, pts = _prihod_scoring(s)
        return [
            ("pozitsiya", str(poz)),
            ("Время работы", _fmt_work_duration(work_sec)),
            ("tejash", _fmt_work_duration(saved_sec)),
            ("kaizen bonus", str(max(0, pts - poz))),
        ]
    if key == "proverka":
        poz, _, saved_sec, pts = _proverka_scoring(s)
        return [
            ("pozitsiya", str(poz)),
            ("Время работы", _fmt_work_duration(work_sec)),
            ("tejash", _fmt_work_duration(saved_sec)),
            ("kaizen bonus", str(max(0, pts - poz))),
        ]
    return [("info", _truncate(s, 28))]


def _fmt_footer_date(day_iso: str) -> str:
    try:
        y, m, d = day_iso.split("-")
        return f"{d}.{m}.{y}"
    except Exception:
        return day_iso


def _parse_work_rest(events: dict[str, str]) -> tuple[str, str]:
    summary = events.get("omborga", "") or ""
    sl = summary.lower()
    ish_m = re.search(r"ish\s+([\d:]+)", sl)
    dam_m = re.search(r"dam\s+([\d:]+)", sl)
    ish_sec = _parse_omborga_time(ish_m.group(1)) if ish_m else 0
    dam_sec = _parse_omborga_time(dam_m.group(1)) if dam_m else 0
    return _fmt_work_duration(ish_sec), _fmt_work_duration(dam_sec)


async def build_card_data(
    *,
    employee: str,
    day_iso: str,
    period: str,
    yday_iso: str,
    session_agg: dict[str, int],
    categories: list[str],
    best_cat: str,
    best_add: int,
    overall_text: str,
    employees: list[str],
    sum_day: Callable[..., Awaitable[int]],
    sum_period: Callable[..., Awaitable[int]],
    get_plan: Callable[..., Awaitable[int | None]],
    sum_day_total: Callable[..., Awaitable[int]],
    employee_tg_map: dict[str, int],
    day_has_any: Callable[..., Awaitable[bool]] | None = None,
    adj_total: int = 0,
) -> DailyReportCardData:
    data = DailyReportCardData(
        day_iso=day_iso,
        employee=employee,
        period=period,
        best_cat=best_cat,
        best_add=best_add,
        overall_text=overall_text,
    )
    tg_set = tg_ids_for_employee(employee, employee_tg_map=employee_tg_map)
    events: dict[str, str] = {}
    if tg_set:
        events = await fetch_merged_latest_by_bot(tg_set, day_iso)
    data.hub_events = dict(events)
    hub_pts = hub_category_points(events)
    merged_agg = dict(session_agg)
    for cat, pts in hub_pts.items():
        if pts <= 0:
            continue
        merged_agg[cat] = pts

    period_sum = 0
    cat_total = 0
    for cat in categories:
        added = int(merged_agg.get(cat) or 0)
        db_today = await sum_day(day_iso, employee, cat)
        if cat == "Счет ТСД":
            added = max(added, db_today)
            today = added
        elif cat in HUB_ONLY_CATEGORIES:
            # Hub kategoriyalari uchun "Бугун" ustunida ham ochko ko'rsatiladi.
            today = added
        else:
            today = db_today
        if added <= 0 and today <= 0:
            continue
        per = await sum_period(period, employee, cat)
        plan = await get_plan(period, employee, cat)
        norm = int(plan) if plan else today
        period_sum += per
        ytxt = "нет"
        if day_has_any:
            if await day_has_any(yday_iso, employee, cat):
                ytxt = str(await sum_day(yday_iso, employee, cat))
        else:
            yday = await sum_day(yday_iso, employee, cat)
            if yday:
                ytxt = str(yday)
        data.categories.append(
            CategoryRow(name=cat, added=added, today=today, period=per, norm=norm, yesterday=ytxt)
        )
        cat_total += added

    data.cat_total = cat_total
    data.period_sum = period_sum
    total_work_sec = 0
    for key in BOT_ORDER:
        summary = events.get(key, "")
        score, wsec = score_bot_summary(key, summary)
        total_work_sec += wsec
        data.bots.append(
            BotRow(
                key=key,
                label=BOT_LABELS.get(key, key).upper(),
                summary=summary,
                score=score,
                metrics=_bot_metrics(key, summary, wsec),
            )
        )
        if summary.strip() and wsec:
            data.work_log.append((BOT_LABELS.get(key, key), _fmt_clock(wsec)))
        if key not in HUB_CATEGORY_BOT_KEYS:
            data.bot_total += score

    face = parse_faceid_summary(events.get("faceid", ""))
    if tg_set and yday_iso:
        yevents = await fetch_merged_latest_by_bot(tg_set, yday_iso)
        yface = parse_faceid_summary(yevents.get("faceid", ""))
        face.qarz_yesterday_min = yface.qarz_today_min
    data.face = face

    if face.active_min > 0:
        data.total_work = face.active_work
    else:
        data.total_work = _fmt_hms(total_work_sec)

    data.grand_total = cat_total + data.bot_total + int(adj_total or 0)
    data.adj_total = int(adj_total or 0)
    data.compare_rows = build_compare_rows(data.categories)
    data.weak_cat, data.weak_add = pick_weakest_category(data.categories)

    scores: list[tuple[str, int, int]] = []
    for emp in employees:
        cat_pts = await sum_day_total(day_iso, emp)
        bot_pts = 0
        work_sec = 0
        tg_set = tg_ids_for_employee(emp, employee_tg_map=employee_tg_map)
        if tg_set:
            ev = await fetch_merged_latest_by_bot(tg_set, day_iso)
            for k in BOT_ORDER:
                if k not in ev:
                    continue
                if k in HUB_CATEGORY_BOT_KEYS:
                    continue
                sc, ws = score_bot_summary(k, ev[k])
                bot_pts += sc
                work_sec += ws
        total = cat_pts + bot_pts
        if total > 0 or emp == employee:
            scores.append((emp, total, work_sec))

    scores.sort(key=lambda x: (-x[1], x[0]))
    max_sc = max((s[1] for s in scores), default=1) or 1
    active = len([s for s in scores if s[1] > 0])
    for i, (name, pts, wsec) in enumerate(scores[:9], 1):
        pct = int(100 * pts / max_sc) if max_sc else 0
        data.leaders.append(LeaderRow(rank=i, name=name, score=pts, work_time=_fmt_clock(wsec), pct=pct))
        if name == employee:
            data.rank = i
    data.rank_total = active or len(scores)
    data.work_ish_time, data.work_dam_time = _parse_work_rest(events)
    data.footer_date = _fmt_footer_date(day_iso)
    data.summary_text, data.recommendation_text = _build_summary_text(data)
    if data.categories:
        data.best_cat, data.best_add = max(
            ((c.name, c.added) for c in data.categories),
            key=lambda x: x[1],
        )
    return data


def _panel(draw, box, fill=PANEL, outline=(38, 58, 92), radius=14, width=2):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def _bar(draw, x, y, w, h, pct, fill=TEAL):
    draw.rounded_rectangle((x, y, x + w, y + h), radius=h // 2, fill=TRACK)
    fw = max(6, int(w * max(0, min(100, pct)) / 100))
    draw.rounded_rectangle((x, y, x + fw, y + h), radius=h // 2, fill=fill)


def _metric_chip(draw, x, y, w, h, label, value, fonts):
    _, _, _, f_b, f_r, f_s = fonts
    _panel(draw, (x, y, x + w, y + h), fill=PANEL2, outline=(45, 65, 95), radius=8, width=1)
    draw.text((x + 8, y + 6), label, fill=MUTED, font=f_s)
    draw.text((x + 8, y + 22), value, fill=WHITE, font=f_b)


def render_daily_report_png(data: DailyReportCardData, avatar: bytes | None = None) -> bytes:
    fonts = _load_fonts()
    f_title, f_score, f_head, f_bold, f_body, f_small = fonts

    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    _panel(draw, (M, M, W - M, H - M), fill=BG, outline=TEAL, radius=18, width=3)

    # Header
    hdr_b = M + 108
    draw.rounded_rectangle((M + 6, M + 6, W - M - 6, hdr_b), radius=14, fill=TEAL_D)
    draw.rounded_rectangle((M + 6, M + 6, W - M - 6, hdr_b - 28), radius=14, fill=TEAL)
    draw.text((M + 28, M + 18), "ЕЖЕДНЕВНЫЙ ОТЧЁТ (ИТОГ)", fill=WHITE, font=f_title)
    draw.text((M + 28, M + 58), f"📅  {data.day_iso}     👤  {data.employee}", fill=WHITE, font=f_body)
    draw.text((M + 28, M + 80), f"🗓  Период (со 2-го): {data.period}", fill=(220, 240, 255), font=f_small)

    if avatar:
        try:
            avs = 80
            av = Image.open(BytesIO(avatar)).convert("RGB").resize((avs, avs))
            mask = Image.new("L", (avs, avs), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, avs, avs), fill=255)
            ax = W - M - avs - 20
            img.paste(av, (ax, M + 14), mask)
            draw.ellipse((ax - 3, M + 11, ax + avs + 3, M + avs + 17), outline=GOLD, width=3)
        except Exception:
            pass

    y = hdr_b + 18
    lx = M + 14
    inner = W - 2 * M - 28

    # Top row heights
    top_h = 300
    c1w = int(inner * 0.46)
    c2w = int(inner * 0.28)
    c3w = inner - c1w - c2w - 24
    c2x = lx + c1w + 12
    c3x = c2x + c2w + 12

    _panel(draw, (lx, y, lx + c1w, y + top_h))
    draw.text((lx + 16, y + 12), "📊  АКТИВНОСТЬ И ПОКАЗАТЕЛИ", fill=ACCENT, font=f_head)

    ty = y + 46
    cols_x = [lx + 14, lx + c1w - 248, lx + c1w - 188, lx + c1w - 128, lx + c1w - 68]
    for i, h in enumerate(("АКТИВНОСТЬ", "ОЧКИ", "СЕГОДНЯ", "ПЕРИОД", "НОРМА")):
        draw.text((cols_x[i], ty), h, fill=MUTED, font=f_small)
    ty += 24
    draw.line((lx + 10, ty, lx + c1w - 10, ty), fill=TRACK, width=2)
    ty += 10

    for row in data.categories[:10]:
        draw.text((cols_x[0], ty), _truncate(row.name, 22), fill=WHITE, font=f_small)
        draw.text((cols_x[1], ty), f"+{row.added}", fill=GREEN, font=f_bold)
        draw.text((cols_x[2], ty), str(row.today), fill=WHITE, font=f_small)
        draw.text((cols_x[3], ty), str(row.period), fill=WHITE, font=f_small)
        draw.text((cols_x[4], ty), str(row.norm), fill=MUTED, font=f_small)
        ty += 26

    draw.text((lx + 14, y + top_h - 52), f"⭐  {data.best_cat} (+{data.best_add})", fill=GOLD, font=f_small)
    draw.text((lx + 14, y + top_h - 28), f"🔥  {_truncate(data.overall_text, 48)}", fill=ORANGE, font=f_small)

    _panel(draw, (c2x, y, c2x + c2w, y + top_h))
    draw.text((c2x + 14, y + 12), "📋  РАСЧЁТ ОЧКОВ", fill=ACCENT, font=f_head)
    ry = y + 48
    for rule in (
        "• Полная качественная работа — +5",
        "• Активный ТСД — +6",
        "• Ошибка/недочёт — минус",
        "• Другие боты — время/рейс",
    ):
        draw.text((c2x + 14, ry), rule, fill=MUTED, font=f_body)
        ry += 28
    ry += 8
    draw.text((c2x + 14, ry), f"Помощник: +{data.cat_total}", fill=GREEN, font=f_bold)
    ry += 26
    draw.text((c2x + 14, ry), f"Другие боты: +{data.bot_total}", fill=GREEN, font=f_bold)

    # Score box — referens: katta raqam = bot ochko
    _panel(draw, (c3x, y, c3x + c3w, y + top_h), fill=PANEL2, outline=ACCENT, radius=14, width=2)
    draw.rectangle((c3x + 8, y + 8, c3x + c3w - 8, y + top_h - 8), outline=(0, 90, 105), width=1)
    draw.text((c3x + 18, y + 16), "ИТОГО ОЧКОВ", fill=MUTED, font=f_body)
    draw.text((c3x + 18, y + 42), f"+{data.bot_total}", fill=GREEN, font=f_score)
    draw.text((c3x + 18, y + 108), "СЕГОДНЯ", fill=ACCENT, font=f_head)
    draw.text((c3x + 18, y + 138), f"📅  Период: {data.period_sum}", fill=WHITE, font=f_small)
    draw.text((c3x + 18, y + 160), f"⏱  Время работы: {data.total_work}", fill=WHITE, font=f_small)
    draw.text((c3x + 18, y + 182), "⏸  Опоздание: нет", fill=MUTED, font=f_small)
    if data.rank:
        draw.text((c3x + 18, y + 210), f"🏆  {data.rank}-е место ({data.rank_total} сотр.)", fill=GOLD, font=f_bold)
    draw.text((c3x + 18, y + 238), f"Итого: +{data.grand_total}", fill=MUTED, font=f_small)

    y += top_h + 16

    # Bots section — referens: har bir qator chip ustunlari
    bot_sec_h = 430
    _panel(draw, (lx, y, W - M - 14, y + bot_sec_h))
    draw.text((lx + 16, y + 12), "🤖  ДРУГИЕ БОТЫ (СЕГОДНЯ)", fill=ACCENT, font=f_head)

    by = y + 50
    row_h = 68
    for bot in data.bots:
        _panel(draw, (lx + 10, by, W - M - 24, by + row_h), fill=PANEL2, outline=(35, 52, 82), radius=10, width=1)
        abbr, col = BOT_BADGE.get(bot.key, ("??", TEAL))
        draw.ellipse((lx + 22, by + 14, lx + 62, by + 54), fill=col)
        tw = draw.textlength(abbr, font=f_bold)
        draw.text((lx + 42 - tw / 2, by + 22), abbr, fill=WHITE, font=f_bold)
        draw.text((lx + 74, by + 10), bot.label, fill=ACCENT, font=f_bold)

        mx = lx + 290
        chip_w = 130
        gap = 10
        for i, (lbl, val) in enumerate(bot.metrics[:4]):
            _metric_chip(draw, mx + i * (chip_w + gap), by + 10, chip_w, 48, lbl, val, fonts)

        sc = f"+{bot.score}" if bot.score else "+0"
        sw = draw.textlength(sc, font=f_head)
        draw.text((W - M - 40 - sw, by + 22), sc, fill=GREEN if bot.score else MUTED, font=f_head)
        by += row_h + 8

    draw.text((lx + 16, y + bot_sec_h - 32), f"📌  ИТОГО С ДРУГИХ БОТОВ: +{data.bot_total}", fill=GOLD, font=f_head)
    y += bot_sec_h + 14

    # Bottom
    bot_h = H - M - y - 10
    half = (inner - 12) // 2
    rx = lx + half + 12

    _panel(draw, (lx, y, lx + half, y + bot_h))
    _panel(draw, (rx, y, W - M - 14, y + bot_h))
    draw.text((lx + 16, y + 12), "📈  РЕЙТИНГ ЭФФЕКТИВНОСТИ ЗА ДЕНЬ", fill=ACCENT, font=f_head)
    draw.text((rx + 16, y + 12), "✅  ВЫПОЛНЕННЫЕ РАБОТЫ (СЕГОДНЯ)", fill=ACCENT, font=f_head)

    ly = y + 48
    for lead in data.leaders:
        medal = "🥇" if lead.rank == 1 else "🥈" if lead.rank == 2 else "🥉" if lead.rank == 3 else f"{lead.rank}."
        nc = GOLD if lead.name == data.employee else WHITE
        draw.text((lx + 14, ly), f"{medal} {_truncate(lead.name, 18)}", fill=nc, font=f_small)
        draw.text((lx + half - 72, ly), f"+{lead.score}", fill=GREEN, font=f_small)
        draw.text((lx + half - 38, ly), lead.work_time or "00:00", fill=MUTED, font=f_small)
        draw.text((lx + half - 8, ly), f"{lead.pct}%", fill=ORANGE if lead.pct >= 70 else MUTED, font=f_small)
        _bar(draw, lx + 14, ly + 20, half - 100, 10, lead.pct)
        ly += 38

    wy = y + 48
    items = data.work_log or [(r.name, f"+{r.added}") for r in data.categories[:6]]
    for label, wt in items[:8]:
        draw.text((rx + 16, wy), f"•  {label}", fill=WHITE, font=f_body)
        draw.text((rx + 260, wy), wt, fill=ACCENT, font=f_bold)
        wy += 32

    buf = BytesIO()
    img.save(buf, format="PNG", compress_level=1)
    return buf.getvalue()


def build_demo_card_data() -> DailyReportCardData:
    y = "нет"
    data = DailyReportCardData(
        day_iso="2026-05-29",
        employee="Mustafoev Abdullo",
        period="2026-05",
        best_cat="Счет ТСД",
        best_add=6,
        overall_text="За вчера данных нет. Сегодня — хороший старт! 💪",
        categories=[
            CategoryRow("Приход", 5, 5, 5, 5, y),
            CategoryRow("Перемещение", 5, 5, 5, 5, y),
            CategoryRow("Фото ТМЦ", 5, 5, 5, 5, y),
            CategoryRow("Счет ТСД", 6, 6, 6, 6, y),
            CategoryRow("Маркеровка", 5, 5, 5, 5, y),
            CategoryRow("АРМ диспетчер", 6, 6, 6, 6, y),
            CategoryRow("Проверка сборки", 5, 5, 5, 5, y),
            CategoryRow("Переоценка", 5, 5, 5, 5, y),
            CategoryRow("Пересчет товаров", 5, 5, 5, 5, y),
            CategoryRow("Места хр", 5, 5, 5, 5, y),
        ],
        bots=[
            BotRow("omborga", "OMBORGA", "Reys: 4, yuk 209m, ish 0:27, dam 0:16", 18, []),
            BotRow("ombor", "OMBOR", "#1 🙋 Заявка сервиса: выполнено, 54 сек", 22, []),
            BotRow("yuk", "YUK", "Yuk #1: ish vaqti 0:39", 17, []),
            BotRow("sklad", "SKLAD", "Papka Datery: sanaldi 1, joy 1, xato 0, kun 2/36", 5, []),
            BotRow("ishxona", "ISHXONA", "Shikoyat (Mustafoev Abdullo): Test2", 0, []),
        ],
        cat_total=31,
        bot_total=62,
        grand_total=93,
        total_work="03:27:16",
        period_sum=31,
        rank=1,
        rank_total=9,
        work_ish_time="01:51",
        work_dam_time="00:16",
        footer_date="29.05.2026",
    )
    data.summary_text, data.recommendation_text = _build_summary_text(data)
    return data


def render_demo_preview_png() -> bytes:
    return render_daily_report_png(build_demo_card_data())
