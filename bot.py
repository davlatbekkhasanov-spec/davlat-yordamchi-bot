import os
import asyncio
import logging
import sqlite3
import shutil
from datetime import datetime, date, timedelta
from io import BytesIO
import html
from zoneinfo import ZoneInfo

from aiogram import Bot, Dispatcher
from aiogram.filters import Command
from aiogram.types import (
    BotCommand,
    BotCommandScopeAllGroupChats,
    BotCommandScopeChat,
    BufferedInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    MenuButtonWebApp,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    WebAppInfo,
)

from cross_bot_hub import (
    BOT_LABELS,
    DB_PATH,
    build_appendix_lines_async,
    fetch_latest_by_bot,
    fetch_merged_latest_by_bot,
    hub_conn,
    hub_db_lock,
    hub_events_for_day,
    ensure_hub_seed,
    init_schema as init_cross_bot_schema,
    record_event,
)
from persist_data import has_railway_volume, persistence_status_line
from startup_health import format_startup_admin_message, run_startup_maintenance
from daily_report_card import (
    BOT_ORDER,
    DailyReportCardData,
    _fmt_clock,
    build_card_data,
    build_demo_card_data,
    score_bot_summary,
)
from points_breakdown import (
    build_daily_breakdown_lines,
    build_period_breakdown_html,
    gather_period_breakdown_rows,
    split_messages,
)
from report_png import (
    render_demo_preview_png,
    render_period_breakdown_png,
    render_ranking_png,
    render_report_png,
)
from employee_photos import (
    init_schema as init_photo_schema,
    load_photo_for_employee,
    save_employee_photo,
    bootstrap_employee_photos,
)
from employee_tg_map import TG_EMPLOYEE, canonical_employee_name, resolve_owner_tg_id, resolve_tg_id, tg_ids_for_employee
from hub_ingest import start_ingest_server
from dmboard_watch import ensure_dmboard_schema, start_dmboard_watcher
from admin_status import (
    BTN_ADMIN_EMP_REPORT,
    BTN_ADMIN_PHOTO,
    BTN_ADMIN_STATUS,
    BTN_ANALYTICS,
    BTN_PREVIEW_REPORT,
    BTN_RANKING,
    admin_status_kb,
    analytics_dashboard_url,
    handle_admin_status,
    live_dashboard_url,
)
from admin_employee_report import (
    BTN_ALL_EMPLOYEES,
    admin_emp_report_kb,
    send_one_employee_report,
)
from admin_ranking_adj import (
    handle_bonus_start,
    handle_cancel as handle_adj_cancel,
    handle_confirm as handle_adj_confirm,
    handle_employee_pick as handle_adj_employee,
    handle_penalty_start,
    handle_points as handle_adj_points,
)
from ranking_adjustments import (
    BTN_ADJ_CONFIRM,
    BTN_BONUS,
    BTN_PENALTY,
    day_adjustment_net,
    init_schema as init_ranking_adj_schema,
)
from hub_reports_sync import (
    enrich_session_agg_from_hub,
    replay_hub_categories_all_days,
    replay_hub_categories_for_day,
    sync_hub_categories_for_tg,
)
from employee_photo_admin import (
    admin_photo_state,
    handle_photo_cancel,
    handle_photo_employee_pick,
    handle_photo_upload,
    start_photo_upload,
)
from ranking_broadcast import (
    build_team_rankings,
    format_ranking_lines,
    init_schema as init_ranking_schema,
    mark_ranking_sent,
    ranking_already_sent,
    ranking_employees,
)
from db_backup import (
    export_payload,
    payload_to_hub_csv,
    payload_to_json_bytes,
    payload_to_reports_csv,
    payload_to_summary_csv,
    restore_all_from_json,
    write_backup_files,
)
from metrics_import import (
    ensure_metrics_seed,
    insert_import_rows,
    parse_import_csv_bytes,
    parse_import_text,
)
from forward_import import (
    aggregate_hub_events,
    forward_message_day,
    forward_reject_hint,
    parse_forward_text,
)


# ============================================================
# КОНФИГ
# ============================================================

logging.basicConfig(level=logging.INFO)

TOKEN = os.getenv("BOT_TOKEN")
if not TOKEN:
    raise RuntimeError("BOT_TOKEN is empty. Set Railway variable BOT_TOKEN.")

if not os.getenv("RAILWAY_ENVIRONMENT") and not os.getenv("ALLOW_LOCAL_YORDAMCHI"):
    raise RuntimeError(
        "Бот-помощник faqat Railway da ishlashi kerak.\n"
        "Notebookda python bot.py ishga tushirmang — ma'lumotlar aralashadi.\n"
        "Dev uchun: ALLOW_LOCAL_YORDAMCHI=1"
    )

GROUP_ID = int(os.getenv("GROUP_ID", "-1001877019294"))
INGEST_CHAT_ID = int(os.getenv("YORDAMCHI_INGEST_CHAT_ID", "0") or "0") or GROUP_ID
TZ = ZoneInfo(os.getenv("TZ", "Asia/Tashkent"))

from bot_security import (
    SpamSlashMiddleware,
    load_security_config,
    make_is_admin,
    verify_bot_identity,
)

_SECURITY_CFG = load_security_config()
ADMINS: set[int] = set(_SECURITY_CFG["admin_ids"])
_IS_ADMIN = make_is_admin(_SECURITY_CFG)


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")


REPORT_TO_GROUP = _env_bool("REPORT_TO_GROUP", True)
_report_admin_raw = os.getenv("REPORT_ADMIN_DM_ID", "").strip()
if _report_admin_raw.isdigit():
    REPORT_ADMIN_DM_ID = int(_report_admin_raw)
else:
    REPORT_ADMIN_DM_ID = min(ADMINS) if ADMINS else 0

# Kunlik reyting (alohida xabar, 00:01) — productionda default yoqilgan
RANKING_BROADCAST_ENABLED = _env_bool("RANKING_BROADCAST_ENABLED", True)
RANKING_BROADCAST_HOUR = int(os.getenv("RANKING_BROADCAST_HOUR", "0") or "0")
RANKING_BROADCAST_MINUTE = int(os.getenv("RANKING_BROADCAST_MINUTE", "1") or "1")
RANKING_TO_GROUP = _env_bool("RANKING_TO_GROUP", False)
_RANKING_CHAT_RAW = os.getenv("RANKING_CHAT_ID", "").strip()
ADJ_TO_GROUP = _env_bool("ADJ_TO_GROUP", True)
POINTS_BREAKDOWN_ENABLED = _env_bool("POINTS_BREAKDOWN_ENABLED", True)


def ranking_chat_id() -> int:
    if _RANKING_CHAT_RAW:
        return int(_RANKING_CHAT_RAW)
    if RANKING_TO_GROUP:
        return GROUP_ID
    return REPORT_ADMIN_DM_ID


def today_local() -> date:
    return datetime.now(TZ).date()

EMPLOYEES = [
    "Sagdullaev Yunus",
    "Shodiboev Shuxrat",
    "Toxirov Muslimbek",
    "Ravshanov Oxunjon",
    "Anvarov Daurbek",
    "Shernazarov Tolib",
    "Azatova Dilnoza",
    "Ravshanov Ziyodullo",
    "Ibodullaev Shoxijaxon",
    "Davronov Davrbek",
    "Rajabov Asadbek",
]

CATEGORIES = [
    "Приход",
    "Перемещение",
    "Фото ТМЦ",
    "Счет ТСД",
    "Маркеровка",
    "АРМ диспетчер",
    "Проверка сборки",
    "Переоценка",
    "Пересчет товаров",
    "Места хр"
]

CAT_LEGACY_RENAME = {
    "Исправление пересортицы": "Проверка сборки",
}

# Qo'lda kiritish — hubdan keladiganlar chiqarib tashlanadi.
# «Проверка сборки» hisobchi botdan.
MANUAL_INPUT_CATEGORIES = [
    c
    for c in CATEGORIES
    if c not in (
        "Места хр",
        "Пересчет товаров",
        "Приход",
        "Маркеровка",
        "Проверка сборки",
        "Счет ТСД",
    )
]

HUB_ONLY_CATEGORIES = frozenset(c for c in CATEGORIES if c not in MANUAL_INPUT_CATEGORIES) | frozenset(
    {"Фасовка", "Исправление пересортицы"}
)


def canonical_category(name: str | None) -> str:
    raw = (name or "").strip()
    return CAT_LEGACY_RENAME.get(raw, raw)

HUB_ONLY_HINTS: dict[str, str] = {
    "Приход": "Автоматически после завершения Прихода в боте учётчика.",
    "Пересчет товаров": "Автоматически после завершения инвентаризации в боте учётчика.",
    "Проверка сборки": "Автоматически после завершения Проверки сборки в боте учётчика.",
    "Места хр": "Автоматически после завершения работы в боте мест хранения.",
    "Маркеровка": "Автоматически после фото и «Завершить» в боте маркировки.",
    "Счет ТСД": "Автоматически со строк закрытых заданий DMBoard (Счет+Расход).",
    "Фасовка": "Автоматически после фото и «Завершить» в боте маркировки (старое имя).",
}

BTN_CANCEL = "❌ Отмена"
CANCEL_TEXTS = frozenset({BTN_CANCEL, "❌ Бекор қилиш"})
BTN_MORE_CAT = "➕ Ещё категория"
MORE_CAT_TEXTS = frozenset({BTN_MORE_CAT, "➕ Яна категория"})
BTN_DONE = "✅ Готово"
DONE_TEXTS = frozenset({BTN_DONE, "✅ Якунлаш"})
BTN_UNDO = "↩️ Отменить"
UNDO_TEXTS = frozenset({BTN_UNDO, "↩️ Ундо"})
BTN_TODAY = "📌 Сегодня"
BTN_YDAY = "📌 Вчера"
BTN_OTHER_DATE = "🗓 Другая дата"
DATE_PICK_TEXTS = frozenset(
    {BTN_TODAY, BTN_YDAY, BTN_OTHER_DATE, "📌 Бугун", "📌 Кеча", "🗓 Бошқа сана"}
)
BTN_ALL_EMP = "✅ Все сотрудники"
ALL_EMP_TEXTS = frozenset({BTN_ALL_EMP, "✅ Ҳамма ходим"})
BTN_ALL_CAT = "✅ Все категории"
ALL_CAT_TEXTS = frozenset({BTN_ALL_CAT, "✅ Ҳамма категория"})
BTN_DEL_CONFIRM = "🗑 Подтверждаю удаление"
DEL_CONFIRM_TEXTS = frozenset({BTN_DEL_CONFIRM, "🗑 Ўчиришни тасдиқлайман"})

# PINлар (ходимларга берилади)
EMPLOYEE_PINS = {
    "Sagdullaev Yunus": "1111",
    "Shodiboev Shuxrat": "1212",
    "Toxirov Muslimbek": "2222",
    "Ravshanov Oxunjon": "3333",
    "Samadov To'lqin": "4444",
    "Shernazarov Tolib": "5555",
    "Azatova Dilnoza": "6666",
    "Ravshanov Ziyodullo": "7777",
    "Ibodullaev Shoxijaxon": "8888",
    "Davronov Davrbek": "9999",
    "Mustafoev Abdullo": "9999",
    "Zaynitdinov Diyorbek": "9999",
    "Rajabov Asadbek": "0000",
    "Rajabboev Pulat": "0000",
}


# ============================================================
# БОТ
# ============================================================

bot = Bot(token=TOKEN)
dp = Dispatcher()

dp.message.middleware(SpamSlashMiddleware(_IS_ADMIN))


# ============================================================
# DB (SQLite hardening)
# ============================================================

conn = hub_conn
cur = conn.cursor()

_DB_RETRIES = 12


async def db_exec(query: str, params: tuple = ()):
    last: sqlite3.OperationalError | None = None
    for attempt in range(_DB_RETRIES):
        async with hub_db_lock:
            try:
                cur.execute(query, params)
                conn.commit()
                return
            except sqlite3.OperationalError as e:
                last = e
                if "locked" not in str(e).lower():
                    raise
        if attempt < _DB_RETRIES - 1:
            await asyncio.sleep(min(0.5, 0.03 * (2**attempt)))
    if last:
        raise last


async def db_fetchone(query: str, params: tuple = ()):
    last: sqlite3.OperationalError | None = None
    for attempt in range(_DB_RETRIES):
        async with hub_db_lock:
            try:
                cur.execute(query, params)
                return cur.fetchone()
            except sqlite3.OperationalError as e:
                last = e
                if "locked" not in str(e).lower():
                    raise
        if attempt < _DB_RETRIES - 1:
            await asyncio.sleep(min(0.5, 0.03 * (2**attempt)))
    if last:
        raise last


async def db_fetchall(query: str, params: tuple = ()):
    last: sqlite3.OperationalError | None = None
    for attempt in range(_DB_RETRIES):
        async with hub_db_lock:
            try:
                cur.execute(query, params)
                return cur.fetchall()
            except sqlite3.OperationalError as e:
                last = e
                if "locked" not in str(e).lower():
                    raise
        if attempt < _DB_RETRIES - 1:
            await asyncio.sleep(min(0.5, 0.03 * (2**attempt)))
    if last:
        raise last


# Tables
cur.execute("""
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day TEXT NOT NULL,
    period TEXT NOT NULL,
    tg_id INTEGER NOT NULL,
    employee TEXT NOT NULL,
    category TEXT NOT NULL,
    value INTEGER NOT NULL,
    created_at TEXT NOT NULL
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS employee_links (
    tg_id INTEGER PRIMARY KEY,
    employee TEXT NOT NULL
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS employee_pins (
    employee TEXT PRIMARY KEY,
    pin TEXT NOT NULL
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS monthly_plans (
    period TEXT NOT NULL,
    employee TEXT NOT NULL,
    category TEXT NOT NULL,
    plan_value INTEGER NOT NULL,
    PRIMARY KEY (period, employee, category)
)
""")

cur.execute("CREATE INDEX IF NOT EXISTS idx_reports_period_emp_cat ON reports(period, employee, category)")
cur.execute("CREATE INDEX IF NOT EXISTS idx_reports_day_emp_cat ON reports(day, employee, category)")
cur.execute("CREATE INDEX IF NOT EXISTS idx_reports_tgid_created ON reports(tg_id, created_at)")
ensure_dmboard_schema(conn)
init_photo_schema(conn)
_photo_boot = bootstrap_employee_photos(conn)
init_ranking_schema(conn)
init_ranking_adj_schema(conn)
conn.commit()


async def seed_pins():
    """PIN jadvali — faqat joriy xodimlar; eski Yadullaev takrorlari tozalanadi."""
    valid = tuple(EMPLOYEE_PINS.keys())
    if valid:
        placeholders = ",".join("?" * len(valid))
        await db_exec(
            f"DELETE FROM employee_pins WHERE employee NOT IN ({placeholders})",
            valid,
        )
    for emp, pin in EMPLOYEE_PINS.items():
        await db_exec(
            "DELETE FROM employee_pins WHERE pin = ? AND employee != ?",
            (pin, emp),
        )
        await db_exec(
            "INSERT OR REPLACE INTO employee_pins(employee, pin) VALUES (?, ?)",
            (emp, pin),
        )


async def migrate_legacy_employee_links():
    """Eski ismlar va tg_id → joriy xodimlar (Pulat / Shoxijaxon / Dilnoza)."""
    from employee_registry import (
        ABDULLO_TG_ID,
        CANONICAL_ABDULLO,
        CANONICAL_DILNOZA,
        CANONICAL_PULAT,
        CANONICAL_SHOXIJAXON,
        DILNOZA_TG_ID,
        OZODBEK_DISPLAY_NAMES,
        PULAT_TG_ID,
        SHOXIJAXON_TG_ID,
        SINDOR_DISPLAY_NAMES,
        SINDOR_LEGACY_TG_ID,
        TUVALOV_DISPLAY_NAMES,
    )

    for old in TUVALOV_DISPLAY_NAMES + ("Tuvalov Farrux", "Тувалов Фаррух"):
        await db_exec(
            "UPDATE reports SET employee = ? WHERE employee = ?",
            (CANONICAL_PULAT, old),
        )
        await db_exec(
            "UPDATE monthly_plans SET employee = ? WHERE employee = ?",
            (CANONICAL_PULAT, old),
        )
        await db_exec(
            "UPDATE employee_pins SET employee = ? WHERE employee = ?",
            (CANONICAL_PULAT, old),
        )
        await db_exec(
            "UPDATE employee_links SET employee = ? WHERE employee = ?",
            (CANONICAL_PULAT, old),
        )

    for old in OZODBEK_DISPLAY_NAMES:
        await db_exec(
            "UPDATE reports SET employee = ? WHERE employee = ?",
            (CANONICAL_SHOXIJAXON, old),
        )
        await db_exec(
            "UPDATE monthly_plans SET employee = ? WHERE employee = ?",
            (CANONICAL_SHOXIJAXON, old),
        )
        await db_exec(
            "UPDATE employee_pins SET employee = ? WHERE employee = ?",
            (CANONICAL_SHOXIJAXON, old),
        )
        await db_exec(
            "UPDATE employee_links SET employee = ? WHERE employee = ?",
            (CANONICAL_SHOXIJAXON, old),
        )

    await db_exec(
        "UPDATE employee_links SET employee = ? WHERE employee LIKE 'Yadullaev%'",
        (CANONICAL_SHOXIJAXON,),
    )
    from employee_registry import CANONICAL_DAURBEK, DAURBEK_TG_ID, TULQIN_LEGACY_TG_ID

    tulqin_names = (
        "Samadov To'lqin",
        "Samadov Tulqin",
        "Samadov Tolqin",
    )
    for old in tulqin_names:
        await db_exec(
            "UPDATE reports SET employee = ? WHERE employee = ?",
            (CANONICAL_DAURBEK, old),
        )
        await db_exec(
            "UPDATE monthly_plans SET employee = ? WHERE employee = ?",
            (CANONICAL_DAURBEK, old),
        )
        await db_exec(
            "UPDATE employee_pins SET employee = ? WHERE employee = ?",
            (CANONICAL_DAURBEK, old),
        )
        await db_exec(
            "UPDATE employee_links SET employee = ? WHERE employee = ?",
            (CANONICAL_DAURBEK, old),
        )
    await db_exec(
        "UPDATE reports SET tg_id = ? WHERE tg_id = ?",
        (DAURBEK_TG_ID, TULQIN_LEGACY_TG_ID),
    )
    await db_exec(
        "UPDATE cross_bot_events SET tg_id = ? WHERE tg_id = ?",
        (DAURBEK_TG_ID, TULQIN_LEGACY_TG_ID),
    )
    await db_exec("DELETE FROM employee_links WHERE tg_id = ?", (TULQIN_LEGACY_TG_ID,))
    await db_exec(
        "INSERT OR REPLACE INTO employee_links(tg_id, employee) VALUES (?, ?)",
        (DAURBEK_TG_ID, CANONICAL_DAURBEK),
    )

    await db_exec(
        "INSERT OR REPLACE INTO employee_links(tg_id, employee) VALUES (?, ?)",
        (SHOXIJAXON_TG_ID, CANONICAL_SHOXIJAXON),
    )
    await db_exec(
        "INSERT OR REPLACE INTO employee_links(tg_id, employee) VALUES (?, ?)",
        (PULAT_TG_ID, CANONICAL_PULAT),
    )
    await db_exec(
        "INSERT OR REPLACE INTO employee_links(tg_id, employee) VALUES (?, ?)",
        (ABDULLO_TG_ID, CANONICAL_ABDULLO),
    )

    for old in SINDOR_DISPLAY_NAMES:
        await db_exec(
            "UPDATE reports SET employee = ? WHERE employee = ?",
            (CANONICAL_DILNOZA, old),
        )
        await db_exec(
            "UPDATE monthly_plans SET employee = ? WHERE employee = ?",
            (CANONICAL_DILNOZA, old),
        )
        await db_exec(
            "UPDATE employee_pins SET employee = ? WHERE employee = ?",
            (CANONICAL_DILNOZA, old),
        )
        await db_exec(
            "UPDATE employee_links SET employee = ? WHERE employee = ?",
            (CANONICAL_DILNOZA, old),
        )
    await db_exec(
        "UPDATE reports SET tg_id = ? WHERE tg_id = ?",
        (DILNOZA_TG_ID, SINDOR_LEGACY_TG_ID),
    )
    await db_exec(
        "UPDATE cross_bot_events SET tg_id = ? WHERE tg_id = ?",
        (DILNOZA_TG_ID, SINDOR_LEGACY_TG_ID),
    )
    await db_exec(
        "DELETE FROM employee_links WHERE tg_id = ?",
        (SINDOR_LEGACY_TG_ID,),
    )
    await db_exec(
        "INSERT OR REPLACE INTO employee_links(tg_id, employee) VALUES (?, ?)",
        (DILNOZA_TG_ID, CANONICAL_DILNOZA),
    )

    from employee_registry import LEGACY_TG_ID_MAP

    for old, new in LEGACY_TG_ID_MAP.items():
        if old == SINDOR_LEGACY_TG_ID:
            continue
        await db_exec(
            "UPDATE reports SET tg_id = ? WHERE tg_id = ?",
            (int(new), int(old)),
        )
        await db_exec("DELETE FROM employee_links WHERE tg_id = ?", (int(old),))


async def migrate_legacy_categories():
    for old, new in CAT_LEGACY_RENAME.items():
        await db_exec(
            "UPDATE reports SET category = ? WHERE category = ?",
            (new, old),
        )
        await db_exec(
            "UPDATE monthly_plans SET category = ? WHERE category = ?",
            (new, old),
        )


async def split_replacement_history():
    """Diyorbek/Behzod ochkolarini Abdullo/Pulat kartasidan ajratish (qaytish kunidan oldin)."""
    from employee_registry import (
        ABDULLO_TG_ID,
        BEHZOD_LEGACY_TG_ID,
        CANONICAL_ABDULLO,
        CANONICAL_BEHZOD,
        CANONICAL_DIYORBEK,
        CANONICAL_PULAT,
        DIYORBEK_LEGACY_TG_ID,
        PULAT_TG_ID,
        REPLACEMENT_HISTORY_FROM,
        RETURN_DAY_ISO,
    )

    await db_exec(
        """
        UPDATE reports
           SET employee = ?, tg_id = ?
         WHERE employee = ?
           AND day >= ? AND day < ?
        """,
        (
            CANONICAL_DIYORBEK,
            DIYORBEK_LEGACY_TG_ID,
            CANONICAL_ABDULLO,
            REPLACEMENT_HISTORY_FROM,
            RETURN_DAY_ISO,
        ),
    )
    await db_exec(
        """
        UPDATE reports
           SET employee = ?
         WHERE employee = ?
           AND day >= ? AND day < ?
        """,
        (
            CANONICAL_BEHZOD,
            CANONICAL_PULAT,
            REPLACEMENT_HISTORY_FROM,
            RETURN_DAY_ISO,
        ),
    )
    await db_exec(
        """
        UPDATE cross_bot_events
           SET tg_id = ?
         WHERE tg_id = ?
           AND day >= ? AND day < ?
        """,
        (
            DIYORBEK_LEGACY_TG_ID,
            ABDULLO_TG_ID,
            REPLACEMENT_HISTORY_FROM,
            RETURN_DAY_ISO,
        ),
    )
    await db_exec(
        """
        UPDATE cross_bot_events
           SET tg_id = ?
         WHERE tg_id = ?
           AND day >= ? AND day < ?
        """,
        (
            BEHZOD_LEGACY_TG_ID,
            PULAT_TG_ID,
            REPLACEMENT_HISTORY_FROM,
            RETURN_DAY_ISO,
        ),
    )


# ============================================================
# КЛАВИАТУРА
# ============================================================

def categories_kb(user_id: int | None = None):
    rows = [[KeyboardButton(text=c)] for c in MANUAL_INPUT_CATEGORIES] + [[KeyboardButton(text=BTN_CANCEL)]]
    if user_id and is_admin(user_id):
        rows.append([KeyboardButton(text=BTN_ADMIN_STATUS), KeyboardButton(text=BTN_PREVIEW_REPORT)])
        rows.append([KeyboardButton(text=BTN_ADMIN_EMP_REPORT), KeyboardButton(text=BTN_ADMIN_PHOTO)])
        rows.append([KeyboardButton(text=BTN_RANKING), KeyboardButton(text=BTN_ANALYTICS)])
        rows.append([KeyboardButton(text=BTN_BONUS), KeyboardButton(text=BTN_PENALTY)])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def after_save_kb(user_id: int | None = None):
    rows = [
        [KeyboardButton(text=BTN_MORE_CAT), KeyboardButton(text=BTN_DONE)],
        [KeyboardButton(text=BTN_UNDO), KeyboardButton(text=BTN_CANCEL)],
        [KeyboardButton(text=BTN_PREVIEW_REPORT)],
    ]
    if user_id and is_admin(user_id):
        rows.append([KeyboardButton(text=BTN_ADMIN_STATUS), KeyboardButton(text=BTN_ADMIN_PHOTO), KeyboardButton(text=BTN_RANKING)])
        rows.append([KeyboardButton(text=BTN_ANALYTICS)])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)

def delete_date_kb():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_TODAY), KeyboardButton(text=BTN_YDAY)],
            [KeyboardButton(text=BTN_OTHER_DATE), KeyboardButton(text=BTN_CANCEL)]
        ],
        resize_keyboard=True
    )

def employees_kb(with_all: bool = False):
    kb = [[KeyboardButton(text=e)] for e in EMPLOYEES]
    if with_all:
        kb.append([KeyboardButton(text=BTN_ALL_EMP)])
    kb.append([KeyboardButton(text=BTN_CANCEL)])
    return ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

def delete_category_kb():
    kb = [[KeyboardButton(text=c)] for c in CATEGORIES]
    kb.append([KeyboardButton(text=BTN_ALL_CAT)])
    kb.append([KeyboardButton(text=BTN_CANCEL)])
    return ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

def confirm_kb():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_DEL_CONFIRM), KeyboardButton(text=BTN_CANCEL)]
        ],
        resize_keyboard=True
    )


# ============================================================
# HELPERS
# ============================================================

user_state: dict[int, dict] = {}
_INTAKE_SKIP_TEXTS = frozenset(
    {
        BTN_ADMIN_STATUS,
        BTN_PREVIEW_REPORT,
        BTN_ADMIN_EMP_REPORT,
        BTN_ADMIN_PHOTO,
        BTN_RANKING,
        BTN_ANALYTICS,
        BTN_BONUS,
        BTN_PENALTY,
        BTN_ADJ_CONFIRM,
        BTN_ALL_EMPLOYEES,
        BTN_ALL_EMP,
        BTN_ALL_CAT,
        BTN_MORE_CAT,
        BTN_DONE,
        BTN_UNDO,
        BTN_CANCEL,
        "❌ Бекор қилиш",
        BTN_TODAY,
        BTN_YDAY,
        BTN_OTHER_DATE,
        "📌 Бугун",
        "📌 Кеча",
        "🗓 Бошқа сана",
        BTN_DEL_CONFIRM,
        "🗑 Ўчиришни тасдиқлайман",
        "📊 Tizim holati",
        "👁 Hisobot ko'rish",
        "👥 Xodim hisoboti",
        "📷 Xodim rasmi",
        "🏆 Reyting",
        "📈 Kaizen tahlil",
        "✅ Тасдиқлаш",
        "✅ Ҳамма ходим",
        "✅ Ҳамма категория",
        "✅ Якунлаш",
        "↩️ Ундо",
        "➕ Яна категория",
        "➕ Бонус очко",
        "➖ Жарима очко",
    }
    | set(EMPLOYEES)
    | set(CATEGORIES)
)


def _skip_report_intake(message: Message) -> bool:
    uid = message.from_user.id if message.from_user else 0
    if uid in user_state:
        return True
    text = (message.text or message.caption or "").strip()
    if not text or text.startswith("/"):
        return True
    if text in _INTAKE_SKIP_TEXTS:
        return True
    return False


def _admin_auto_intake_filter(message: Message) -> bool:
    """Faqat hisobot matni — tugmalar boshqa handlerlarga o'tsin."""
    if not is_private(message):
        return False
    if not message.from_user or not is_admin(message.from_user.id):
        return False
    if message.document or not (message.text or message.caption):
        return False
    return not _skip_report_intake(message)


async def _save_hub_items(items: list[dict]) -> list[dict]:
    if not items:
        return []
    merged = aggregate_hub_events(items)
    for row in merged:
        await record_event(
            tg_id=int(row["tg_id"]),
            day=row["day"],
            bot_key=row["bot_key"],
            summary=row["summary"],
        )
    return merged

def is_private(m: Message) -> bool:
    return m.chat.type == "private"

def is_admin(user_id: int) -> bool:
    return _IS_ADMIN(user_id)

def get_period_key(d: date | None = None) -> str:
    """
    Период ҳар ой 2-санада бошланади.
    1-сана -> олдинги ой периодида.
    """
    d = d or date.today()
    if d.day >= 2:
        return d.strftime("%Y-%m")
    prev = d.replace(day=1) - timedelta(days=1)
    return prev.strftime("%Y-%m")

def motivational(delta: int) -> str:
    if delta >= 10:
        return "🔥 Отлично! Сегодня темп очень высокий!"
    if delta >= 1:
        return "👏 Очень хорошо! Выше, чем вчера!"
    if delta == 0:
        return "💪 Стабильно! Ещё чуть давления — и будет ещё лучше!"
    if delta <= -10:
        return "🫶 Ничего страшного. Сегодня чуть ниже — завтра наверстаем!"
    return "🙂 Сегодня чуть меньше. Не сдаёмся — снова поднимем темп!"

def box(lines: list[str], title: str | None = None) -> str:
    lines = [html.escape("" if x is None else str(x)) for x in lines]
    if title:
        lines = [html.escape(title), *lines]

    width = max([len(x) for x in lines] + [0])
    top = "┏" + "━" * (width + 2) + "┓"
    mid = ["┃ " + ln.ljust(width) + " ┃" for ln in lines]
    bottom = "┗" + "━" * (width + 2) + "┛"
    return "<pre>" + "\n".join([top, *mid, bottom]) + "</pre>"

def report_chat_id(private_fallback: int = 0) -> int:
    if REPORT_TO_GROUP:
        return GROUP_ID
    return REPORT_ADMIN_DM_ID or private_fallback


async def safe_report_send(html_text: str, *, private_fallback: int = 0):
    chat_id = report_chat_id(private_fallback)
    try:
        await bot.send_message(chat_id, html_text, parse_mode="HTML")
    except Exception as e:
        logging.exception("Hisobot xabarini yuborishda xato (chat=%s): %s", chat_id, e)


async def send_period_points_breakdown(ref: date, period: str) -> None:
    """Period reytingdan keyin jamoa ochko jadvali (PNG)."""
    if not POINTS_BREAKDOWN_ENABLED:
        return
    try:
        rows = await gather_period_breakdown_rows(
            ref,
            period,
            employees=ranking_employees(EMPLOYEES),
            sum_period_total=sum_period_total,
            employee_tg_map=await employee_tg_map(),
        )
        if not rows:
            return
        png = await render_period_breakdown_png(period, ref, rows)
        await safe_ranking_send_png(
            png,
            caption=f"📊 Таблица очков · {period} · {ref.isoformat()}",
        )
    except Exception:
        logging.exception("Period ochko PNG xato, matn fallback")
        parts = await build_period_breakdown_html(
            ref,
            period,
            employees=ranking_employees(EMPLOYEES),
            sum_period_total=sum_period_total,
            employee_tg_map=await employee_tg_map(),
        )
        for part in parts:
            await safe_ranking_send(part)


async def safe_report_send_photo(png: bytes, caption: str = "", *, private_fallback: int = 0):
    chat_id = report_chat_id(private_fallback)
    try:
        await bot.send_photo(
            chat_id,
            BufferedInputFile(png, filename="kunlik_hisobot.png"),
            caption=caption[:1024] if caption else None,
        )
    except Exception as e:
        logging.exception("Hisobot PNG yuborishda xato (chat=%s): %s", chat_id, e)
        raise


async def safe_ranking_send(html_text: str) -> None:
    chat_id = ranking_chat_id()
    try:
        await bot.send_message(chat_id, html_text, parse_mode="HTML")
    except Exception as e:
        logging.exception("Kunlik reyting yuborishda xato (chat=%s): %s", chat_id, e)
        raise


async def safe_ranking_send_png(png: bytes, caption: str = "") -> None:
    chat_id = ranking_chat_id()
    try:
        await bot.send_photo(
            chat_id,
            BufferedInputFile(png, filename="kunlik_reyting.png"),
            caption=caption[:1024] if caption else None,
        )
    except Exception as e:
        logging.exception("Kunlik reyting PNG yuborishda xato (chat=%s): %s", chat_id, e)
        raise


async def broadcast_daily_ranking(day_iso: str | None = None, *, force: bool = False) -> bool:
    """Period bo'yicha yig'ilgan reyting. 00:01 da kechagi kun holati."""
    if day_iso:
        ref = date.fromisoformat(day_iso)
    else:
        ref = today_local() - timedelta(days=1)
    send_key = ref.isoformat()
    if not force and await ranking_already_sent(db_fetchone, send_key):
        logging.info("Period reyting allaqachon yuborilgan: %s", send_key)
        return False

    leaders, active, period = await build_team_rankings(
        ref,
        employees=ranking_employees(EMPLOYEES),
        sum_period_total=sum_period_total,
        get_period_key=get_period_key,
        employee_tg_map=await employee_tg_map(),
        db_fetchone=db_fetchone,
    )
    try:
        png = await render_ranking_png(period, ref, leaders, active)
        await safe_ranking_send_png(png)
    except Exception:
        logging.exception("Reyting PNG xato, matn fallback")
        lines = format_ranking_lines(period, ref, leaders, active)
        await safe_ranking_send(box(lines, title="🏆 РЕЙТИНГ ЗА ПЕРИОД"))
    await send_period_points_breakdown(ref, period)
    await mark_ranking_sent(db_exec, send_key)
    logging.info("Рейтинг периода отправлен: %s / %s (%s faol)", period, send_key, active)
    return True


async def maybe_catchup_ranking() -> None:
    if not RANKING_BROADCAST_ENABLED:
        return
    now = datetime.now(TZ)
    if now.hour == 0 and now.minute < RANKING_BROADCAST_MINUTE:
        return
    yday = (today_local() - timedelta(days=1)).isoformat()
    if await ranking_already_sent(db_fetchone, yday):
        return
    await broadcast_daily_ranking(yday)


def setup_scheduler():
    from apscheduler.schedulers.asyncio import AsyncIOScheduler
    from apscheduler.triggers.cron import CronTrigger

    scheduler = AsyncIOScheduler(timezone=TZ)

    if RANKING_BROADCAST_ENABLED:
        async def _job():
            try:
                await broadcast_daily_ranking()
            except Exception:
                logging.exception("Rejalashtirilgan kunlik reyting xato")

        scheduler.add_job(
            _job,
            CronTrigger(
                hour=RANKING_BROADCAST_HOUR,
                minute=RANKING_BROADCAST_MINUTE,
                timezone=TZ,
            ),
            id="daily_ranking_broadcast",
            replace_existing=True,
        )
        logging.info(
            "Kunlik reyting rejalashtirildi: %02d:%02d (%s)",
            RANKING_BROADCAST_HOUR,
            RANKING_BROADCAST_MINUTE,
            TZ,
        )

    scheduler.add_job(
        _auto_backup_db,
        CronTrigger(hour=23, minute=50, timezone=TZ),
        id="auto_backup_db",
        replace_existing=True,
    )
    scheduler.start()
    logging.info("Kunlik auto-backup: 23:50 (%s)", TZ)
    return scheduler


async def fetch_user_avatar(user_id: int) -> bytes | None:
    try:
        photos = await bot.get_user_profile_photos(user_id, limit=1)
        if not photos.photos:
            return None
        file = await bot.get_file(photos.photos[0][-1].file_id)
        if not file.file_path:
            return None
        buf = BytesIO()
        await bot.download_file(file.file_path, buf)
        return buf.getvalue()
    except Exception:
        return None


async def get_employee_photo(user_id: int, employee: str | None = None) -> bytes | None:
    subject_tg_id = resolve_owner_tg_id(employee) if employee else None

    saved = await load_photo_for_employee(
        db_fetchone,
        tg_id=subject_tg_id,
        employee=employee,
    )
    if saved:
        return saved
    if subject_tg_id:
        return await fetch_user_avatar(subject_tg_id)
    if user_id and not employee:
        return await fetch_user_avatar(user_id)
    return None


async def _persist_employee_photo(*, employee: str, data: bytes, tg_id: int | None = None) -> None:
    await save_employee_photo(db_exec, employee=employee, data=data, tg_id=tg_id)


async def employee_tg_map() -> dict[str, int]:
    rows = await db_fetchall("SELECT tg_id, employee FROM employee_links")
    linked = {r["employee"]: int(r["tg_id"]) for r in rows}
    out: dict[str, int] = {}
    for emp in EMPLOYEES:
        tid = resolve_owner_tg_id(emp) or resolve_tg_id(emp, linked=linked)
        if tid:
            out[emp] = tid
    return out


async def _merge_auto_day_cats(emp: str, today_iso: str, agg: dict[str, int]) -> dict[str, int]:
    out = dict(agg)
    for cat in CATEGORIES:
        if cat in MANUAL_INPUT_CATEGORIES:
            continue
        v = await sum_day(today_iso, emp, cat)
        if v > 0:
            out[cat] = max(int(out.get(cat) or 0), v)
    return out


async def _session_agg_for_employee(emp: str) -> dict[str, int]:
    today_iso = today_local().isoformat()
    agg: dict[str, int] = {}
    for cat in CATEGORIES:
        v = await sum_day(today_iso, emp, cat)
        if v > 0:
            agg[cat] = v
    etg_map = await employee_tg_map()
    return await enrich_session_agg_from_hub(emp, today_iso, agg, employee_tg_map=etg_map)


async def _session_agg(uid: int, emp: str, state: dict | None) -> dict[str, int]:
    session = (state or {}).get("session") or []
    today_iso = today_local().isoformat()
    if session:
        agg: dict[str, int] = {}
        for it in session:
            agg[it["category"]] = agg.get(it["category"], 0) + int(it["added"])
    else:
        agg = {}
        for cat in CATEGORIES:
            v = await sum_day(today_iso, emp, cat)
            if v > 0:
                agg[cat] = v
    agg = await _merge_auto_day_cats(emp, today_iso, agg)
    etg_map = await employee_tg_map()
    return await enrich_session_agg_from_hub(emp, today_iso, agg, employee_tg_map=etg_map)


async def build_report_png_for_user(uid: int, emp: str, agg: dict[str, int]) -> tuple[bytes, object] | None:
    today = today_local()
    today_iso = today.isoformat()
    yday_iso = (today - timedelta(days=1)).isoformat()
    period = get_period_key(today)
    etg_map = await employee_tg_map()
    agg = await enrich_session_agg_from_hub(emp, today_iso, dict(agg), employee_tg_map=etg_map)
    best_cat, best_add = max(agg.items(), key=lambda x: x[1]) if agg else ("", 0)

    today_total = 0
    yday_total = 0
    for cat in agg.keys():
        today_total += await sum_day(today_iso, emp, cat)
        if await day_has_any(yday_iso, emp, cat):
            yday_total += await sum_day(yday_iso, emp, cat)

    if yday_total == 0:
        overall_text = "За вчера данных нет. Сегодня — хороший старт! 💪"
    else:
        overall_delta = today_total - yday_total
        overall_text = f"К вчерашнему: {overall_delta:+d}. {motivational(overall_delta)}"

    avatar = await get_employee_photo(uid, employee=emp)
    adj = await day_adjustment_net(db_fetchone, today_iso, emp)
    card = await build_card_data(
        employee=emp,
        day_iso=today_iso,
        period=period,
        yday_iso=yday_iso,
        session_agg=agg,
        categories=CATEGORIES,
        best_cat=best_cat,
        best_add=best_add,
        overall_text=overall_text,
        employees=EMPLOYEES,
        sum_day=sum_day,
        sum_period=sum_period,
        get_plan=get_plan,
        sum_day_total=sum_day_total,
        employee_tg_map=etg_map,
        day_has_any=day_has_any,
        adj_total=adj,
    )
    if card.grand_total == 0 and not card.categories:
        return None
    png = await render_report_png(card, avatar=avatar)
    return png, card


async def send_report_preview(message: Message, *, demo: bool = False) -> None:
    uid = message.from_user.id if message.from_user else 0
    if demo:
        png = await render_demo_preview_png()
        card = build_demo_card_data()
        note = "📎 Образец (демо). Реальный отчёт — введите категорию и нажмите 👁."
    else:
        state = user_state.get(uid, {})
        emp = state.get("employee") or await get_linked_employee(uid)
        if not emp:
            await message.answer("Сначала выполните /link и /start.")
            return
        agg = await _session_agg(uid, emp, state)
        built = await build_report_png_for_user(uid, emp, agg)
        if not built:
            png = await render_demo_preview_png()
            card = build_demo_card_data()
            note = "⚠️ Пока нет данных — показан образец. Добавьте категорию или /preview_demo"
        else:
            png, card = built
            note = f"👁 Предпросмотр · {emp} · +{card.grand_total} очков (в группу ещё не отправлено)"
    await message.answer_photo(
        BufferedInputFile(png, filename="preview.png"),
        caption=note,
    )
    domain = os.getenv("RAILWAY_PUBLIC_DOMAIN", "").strip()
    if domain:
        url = domain if domain.startswith("http") else f"https://{domain}"
        await message.answer(f"🌐 Образец в браузере: {url}/preview")


# DB query helpers
async def get_linked_employee(tg_id: int) -> str | None:
    from metrics_import import resolve_employee_name

    row = await db_fetchone("SELECT employee FROM employee_links WHERE tg_id = ?", (tg_id,))
    if not row:
        raw = TG_EMPLOYEE.get(int(tg_id))
        if not raw:
            return None
        emp = resolve_employee_name(canonical_employee_name(raw), EMPLOYEES) or resolve_employee_name(raw, EMPLOYEES)
        if emp and emp in EMPLOYEES:
            await db_exec(
                "INSERT OR REPLACE INTO employee_links(tg_id, employee) VALUES (?, ?)",
                (tg_id, emp),
            )
            return emp
        return None

    canon = canonical_employee_name(row["employee"])
    emp = resolve_employee_name(canon, EMPLOYEES) or resolve_employee_name(row["employee"], EMPLOYEES)
    if emp and emp in EMPLOYEES:
        if emp != row["employee"]:
            await db_exec(
                "UPDATE employee_links SET employee = ? WHERE tg_id = ?",
                (emp, tg_id),
            )
        return emp
    return row["employee"] if row["employee"] in EMPLOYEES else None


async def keyboard_for_user(uid: int) -> ReplyKeyboardMarkup | ReplyKeyboardRemove:
    """Har javobdan keyin tugmalar yo'qolmasligi uchun."""
    if await get_linked_employee(uid):
        return categories_kb(uid)
    if is_admin(uid):
        return admin_status_kb()
    return ReplyKeyboardRemove()

async def sum_day(day_iso: str, employee: str, category: str) -> int:
    row = await db_fetchone("""
        SELECT COALESCE(SUM(value),0) AS s FROM reports
        WHERE day = ? AND employee = ? AND category = ?
    """, (day_iso, employee, category))
    return int(row["s"] or 0)

async def sum_day_total(day_iso: str, employee: str) -> int:
    row = await db_fetchone("""
        SELECT COALESCE(SUM(value),0) AS s FROM reports
        WHERE day = ? AND employee = ?
    """, (day_iso, employee))
    return int(row["s"] or 0)

async def sum_period(period: str, employee: str, category: str) -> int:
    row = await db_fetchone("""
        SELECT COALESCE(SUM(value),0) AS s FROM reports
        WHERE period = ? AND employee = ? AND category = ?
    """, (period, employee, category))
    return int(row["s"] or 0)

async def sum_period_total(period: str, employee: str) -> int:
    row = await db_fetchone("""
        SELECT COALESCE(SUM(value),0) AS s FROM reports
        WHERE period = ? AND employee = ?
    """, (period, employee))
    return int(row["s"] or 0)

async def day_has_any(day_iso: str, employee: str, category: str) -> bool:
    row = await db_fetchone("""
        SELECT 1 AS ok FROM reports
        WHERE day = ? AND employee = ? AND category = ?
        LIMIT 1
    """, (day_iso, employee, category))
    return row is not None

async def get_plan(period: str, employee: str, category: str) -> int | None:
    row = await db_fetchone("""
        SELECT plan_value FROM monthly_plans
        WHERE period = ? AND employee = ? AND category = ?
    """, (period, employee, category))
    return int(row["plan_value"]) if row else None

def parse_iso_date(s: str) -> str | None:
    s = s.strip()
    try:
        # YYYY-MM-DD
        datetime.strptime(s, "%Y-%m-%d")
        return s
    except Exception:
        return None

def fair_grade_from_totals(employee_total: int, totals: list[int]) -> tuple[str, str]:
    """
    Адолатли баҳолаш: жамоа ичидаги кунлик натижаларга нисбатан процентил.
    totals: барча ходимларнинг total’и
    """
    if not totals:
        return ("—", "Пока нет данных.")
    sorted_totals = sorted(totals)
    n = len(sorted_totals)
    if n == 1:
        return ("A", "Вы один — хороший темп!")

    # rank (0..n-1)
    rank = 0
    for v in sorted_totals:
        if employee_total >= v:
            rank += 1
    percentile = rank / n  # 0..1

    if employee_total == 0:
        return ("D", "Сегодня ещё нет старта. Откроем день хотя бы одной работой 💪")

    if percentile >= 0.90:
        return ("A+", "Лидер! Если удержим темп — будет отличный результат 🔥")
    if percentile >= 0.70:
        return ("A", "Отлично! Сохраним стабильность — выйдете в лидеры 👏")
    if percentile >= 0.45:
        return ("B", "Нормальный темп. Ещё чуть давления — результат будет выше 💪")
    if percentile >= 0.25:
        return ("C", "Средне. Усилим пару направлений — рост будет быстрее 🙂")
    return ("D", "Сегодня ниже. Не сдаёмся — завтра наверстаем 🫶")


# ============================================================
# /link /start /cancel
# ============================================================

@dp.message(Command("link"))
async def link_employee(message: Message):
    if not is_private(message):
        return

    parts = message.text.strip().split()
    if len(parts) != 2:
        await message.answer("✅ Для привязки: <b>/link 1234</b>", parse_mode="HTML")
        return

    pin = parts[1]
    row = await db_fetchone("SELECT employee FROM employee_pins WHERE pin = ?", (pin,))
    if not row:
        await message.answer("❌ Неверный PIN. Запросите PIN у администратора.")
        return

    employee = canonical_employee_name(row["employee"])
    if employee not in EMPLOYEES:
        await message.answer("❌ PIN привязан к бывшему сотруднику. Запросите новый PIN у администратора.")
        return
    await db_exec(
        "INSERT OR REPLACE INTO employee_links(tg_id, employee) VALUES (?, ?)",
        (message.from_user.id, employee)
    )

    await message.answer(f"✅ Привязано: <b>{html.escape(employee)}</b>\nТеперь нажмите /start.", parse_mode="HTML")


@dp.message(Command("start"))
async def start(message: Message):
    if not is_private(message):
        return

    uid = message.from_user.id
    emp = await get_linked_employee(uid)
    if not emp:
        if is_admin(uid):
            await message.answer(
                "Вы администратор. Можно также привязаться PIN: <b>/link 1234</b>\n\n"
                "Нажмите кнопку, чтобы посмотреть состояние системы 👇",
                parse_mode="HTML",
                reply_markup=admin_status_kb(),
            )
        else:
            await message.answer(
                "Вы ещё не привязаны.\nПривяжитесь PIN, который дал администратор:\n<b>/link 1234</b>",
                parse_mode="HTML",
                reply_markup=ReplyKeyboardRemove(),
            )
        return

    user_state[message.from_user.id] = {"employee": emp, "session": []}
    try:
        asyncio.create_task(sync_hub_categories_for_tg(uid, today_local().isoformat()))
    except Exception:
        logging.debug("Hub sync on /start skipped", exc_info=True)
    await message.answer(
        f"✅ Здравствуйте, <b>{html.escape(emp)}</b>!\n📌 Выберите категорию:",
        parse_mode="HTML",
        reply_markup=categories_kb(message.from_user.id),
    )


@dp.message(Command("cancel"))
async def cancel_cmd(message: Message):
    if not is_private(message):
        return
    uid = message.from_user.id if message.from_user else 0
    if await handle_adj_cancel(
        message,
        user_state=user_state,
        is_admin=is_admin,
        admin_status_kb=admin_status_kb,
    ):
        return
    user_state.pop(uid, None)
    await message.answer("Отменено. /start", reply_markup=ReplyKeyboardRemove())


# ============================================================
# Admin: xodim rasmi (boshqa handlerlar oldin)
# ============================================================

@dp.message(lambda m: is_private(m) and m.text in {BTN_ADMIN_EMP_REPORT, "👥 Xodim hisoboti"} and is_admin(m.from_user.id))
async def admin_emp_report_start(message: Message):
    uid = message.from_user.id if message.from_user else 0
    user_state[uid] = {"admin_emp_report": {"step": "pick"}}
    await message.answer(
        "👥 Чью <b>сегодняшнюю</b> карточку отчёта показать?\n"
        "Отправлю только вам (не в группу).",
        parse_mode="HTML",
        reply_markup=admin_emp_report_kb(EMPLOYEES),
    )


@dp.message(
    lambda m: is_private(m)
    and is_admin(m.from_user.id)
    and m.from_user
    and user_state.get(m.from_user.id, {}).get("admin_emp_report", {}).get("step") == "pick"
    and m.text in (EMPLOYEES + list(ALL_EMP_TEXTS) + [BTN_ALL_EMPLOYEES])
)
async def admin_emp_report_pick(message: Message):
    uid = message.from_user.id if message.from_user else 0
    text = (message.text or "").strip()
    user_state.pop(uid, None)

    if text in ALL_EMP_TEXTS or text == BTN_ALL_EMPLOYEES:
        await message.answer(
            f"⏳ Отправляю отчёты {len(EMPLOYEES)} сотрудников…",
            reply_markup=admin_status_kb(),
        )
        sent = 0
        for emp in EMPLOYEES:
            ok = await send_one_employee_report(
                message,
                emp=emp,
                session_agg_for_employee=_session_agg_for_employee,
                build_report_png_for_user=build_report_png_for_user,
                today_local=today_local,
            )
            if ok:
                sent += 1
            await asyncio.sleep(0.4)
        await message.answer(f"✅ Готово: отправлено {sent}/{len(EMPLOYEES)} отчётов.")
        return

    await send_one_employee_report(
        message,
        emp=text,
        session_agg_for_employee=_session_agg_for_employee,
        build_report_png_for_user=build_report_png_for_user,
        today_local=today_local,
    )
    await message.answer("👇 Выберите другого сотрудника или воспользуйтесь кнопками.", reply_markup=admin_status_kb())


@dp.message(lambda m: is_private(m) and m.text in {BTN_BONUS, "➕ Бонус очко"} and is_admin(m.from_user.id))
async def admin_bonus_start(message: Message):
    await handle_bonus_start(
        message,
        user_state=user_state,
        employees=EMPLOYEES,
        employees_kb=employees_kb,
        admin_status_kb=admin_status_kb,
        is_admin=is_admin,
    )


@dp.message(lambda m: is_private(m) and m.text in {BTN_PENALTY, "➖ Жарима очко"} and is_admin(m.from_user.id))
async def admin_penalty_start(message: Message):
    await handle_penalty_start(
        message,
        user_state=user_state,
        employees=EMPLOYEES,
        employees_kb=employees_kb,
        is_admin=is_admin,
    )


@dp.message(
    lambda m: is_private(m)
    and m.text in EMPLOYEES
    and is_admin(m.from_user.id)
    and m.from_user
    and "admin_rank_adj" in user_state.get(m.from_user.id, {})
)
async def admin_adj_employee(message: Message):
    await handle_adj_employee(
        message,
        user_state=user_state,
        employees=EMPLOYEES,
        is_admin=is_admin,
    )


@dp.message(
    lambda m: is_private(m)
    and m.text
    and m.text.isdigit()
    and is_admin(m.from_user.id)
    and m.from_user
    and user_state.get(m.from_user.id, {}).get("admin_rank_adj", {}).get("step") == "points"
)
async def admin_adj_points(message: Message):
    await handle_adj_points(
        message,
        user_state=user_state,
        is_admin=is_admin,
    )


@dp.message(lambda m: is_private(m) and m.text in {BTN_ADJ_CONFIRM, "✅ Тасдиқлаш"} and is_admin(m.from_user.id))
async def admin_adj_confirm(message: Message):
    await handle_adj_confirm(
        message,
        bot=bot,
        user_state=user_state,
        db_execute=db_exec,
        db_fetchone=db_fetchone,
        is_admin=is_admin,
        get_period_key=get_period_key,
        today_local=today_local,
        admin_status_kb=admin_status_kb,
        group_id=GROUP_ID,
        adj_to_group=ADJ_TO_GROUP,
    )


@dp.message(
    lambda m: is_private(m)
    and m.text in CANCEL_TEXTS
    and is_admin(m.from_user.id)
    and m.from_user
    and "admin_rank_adj" in user_state.get(m.from_user.id, {})
)
async def admin_adj_cancel_btn(message: Message):
    await handle_adj_cancel(
        message,
        user_state=user_state,
        is_admin=is_admin,
        admin_status_kb=admin_status_kb,
    )


@dp.message(lambda m: is_private(m) and m.text in {BTN_ADMIN_PHOTO, "📷 Xodim rasmi"} and is_admin(m.from_user.id))
async def admin_photo_start(message: Message):
    await start_photo_upload(message, EMPLOYEES)


@dp.message(
    lambda m: is_private(m)
    and is_admin(m.from_user.id)
    and m.from_user
    and m.from_user.id in admin_photo_state
)
async def admin_photo_flow(message: Message):
    uid = message.from_user.id if message.from_user else 0
    st = admin_photo_state.get(uid, {})

    if await handle_photo_cancel(message, admin_status_kb):
        return
    if st.get("step") == "employee" and message.photo:
        await message.answer(
            "Сначала выберите сотрудника из списка.\n"
            "После нажатия имени должно появиться «Теперь отправьте фото»."
        )
        return
    if message.photo and await handle_photo_upload(
        message,
        bot,
        save_photo=_persist_employee_photo,
        admin_status_kb=admin_status_kb,
    ):
        return
    if st.get("step") == "upload" and message.text:
        await message.answer("📷 Теперь отправьте фото (файл изображения).")
        return
    if message.text:
        await handle_photo_employee_pick(
            message,
            employees=EMPLOYEES,
            employee_tg_map=await employee_tg_map(),
            admin_status_kb=admin_status_kb,
        )


@dp.message(
    lambda m: is_private(m)
    and m.text in CANCEL_TEXTS
    and not (m.from_user and m.from_user.id in admin_photo_state)
)
async def cancel_btn(message: Message):
    uid = message.from_user.id if message.from_user else 0
    user_state.pop(uid, None)
    kb = admin_status_kb() if is_admin(uid) else ReplyKeyboardRemove()
    await message.answer("Отменено.", reply_markup=kb)


# ============================================================
# Категория -> Сон (ГУРУҲГА СПАМ ЙЎҚ)
# ============================================================

@dp.message(
    lambda m: is_private(m)
    and canonical_category(m.text) in HUB_ONLY_CATEGORIES
    and not (
        user_state.get(m.from_user.id if m.from_user else 0, {}).get("admin_delete", {}).get("step")
        == "category"
    )
)
async def hub_only_category(message: Message):
    cat = canonical_category(message.text)
    hint = HUB_ONLY_HINTS.get(cat, "")
    await message.answer(
        "❗ Эту категорию нельзя вводить вручную в боте-помощнике.\n"
        f"{hint}\n\n"
        "Если уже завершили в рабочем боте, нажмите /start — данные обновятся.\n"
        "Admin: /synccategories",
        reply_markup=categories_kb(message.from_user.id),
    )


@dp.message(lambda m: is_private(m) and canonical_category(m.text) in MANUAL_INPUT_CATEGORIES)
async def select_category(message: Message):
    state = user_state.get(message.from_user.id)
    if not state:
        await message.answer("Сначала нажмите /start.")
        return
    state["category"] = canonical_category(message.text)
    await message.answer("✍️ Введите число (только цифры):", reply_markup=ReplyKeyboardRemove())


@dp.message(lambda m: is_private(m) and m.text and m.text.isdigit())
async def save_number(message: Message):
    state = user_state.get(message.from_user.id)
    if not state or "employee" not in state or "category" not in state:
        await message.answer("Сначала нажмите /start.")
        return

    emp = state["employee"]
    cat = state["category"]
    if cat not in MANUAL_INPUT_CATEGORIES:
        state.pop("category", None)
        await message.answer(
            "❗ Эту категорию нельзя вводить вручную в боте-помощнике.\n"
            "Данные учитываются автоматически из рабочих ботов.",
            reply_markup=categories_kb(message.from_user.id),
        )
        return
    add_val = int(message.text)

    today = date.today()
    today_iso = today.isoformat()
    yday_iso = (today - timedelta(days=1)).isoformat()
    period = get_period_key(today)
    now_iso = datetime.now().isoformat(timespec="seconds")

    try:
        await db_exec(
            """
            INSERT INTO reports(day, period, tg_id, employee, category, value, created_at)
            VALUES (?,?,?,?,?,?,?)
            """,
            (today_iso, period, message.from_user.id, emp, cat, add_val, now_iso),
        )
    except sqlite3.OperationalError as e:
        if "locked" in str(e).lower():
            await message.answer(
                "⏳ База временно занята. Подождите 5–10 секунд и отправьте число снова.",
                reply_markup=categories_kb(message.from_user.id),
            )
            return
        raise

    today_sum = await sum_day(today_iso, emp, cat)
    period_sum = await sum_period(period, emp, cat)

    if await day_has_any(yday_iso, emp, cat):
        yday_sum = await sum_day(yday_iso, emp, cat)
        delta = today_sum - yday_sum
        ytxt = f"К вчерашнему: {delta:+d}"
        mot_delta = delta
    else:
        ytxt = "Вчера: не введено"
        mot_delta = 0

    plan = await get_plan(period, emp, cat)
    if plan and plan > 0:
        pct = int((period_sum / plan) * 100)
        left = max(plan - period_sum, 0)
        plan_txt = f"План: {period_sum}/{plan} ({pct}%) | Осталось: {left}"
    else:
        plan_txt = "План: не задан"

    state.setdefault("session", []).append({"category": cat, "added": add_val})
    state.pop("category", None)

    await message.answer(
        f"✅ Сохранено.\n"
        f"🧩 {cat}\n"
        f"Итого сегодня: <b>{today_sum}</b> ({ytxt})\n"
        f"Период (со 2-го числа): <b>{period_sum}</b>\n"
        f"{plan_txt}\n\n"
        f"{motivational(mot_delta)}\n"
        f"Что дальше?",
        parse_mode="HTML",
        reply_markup=after_save_kb(message.from_user.id)
    )


@dp.message(lambda m: is_private(m) and m.text in MORE_CAT_TEXTS)
async def again_category(message: Message):
    state = user_state.get(message.from_user.id)
    if not state:
        await message.answer("Сначала нажмите /start.")
        return
    await message.answer(
        "📌 Выберите категорию:",
        reply_markup=categories_kb(message.from_user.id),
    )


@dp.message(lambda m: is_private(m) and m.text in DONE_TEXTS)
async def finalize_report(message: Message):
    state = user_state.get(message.from_user.id)
    if not state or not state.get("session"):
        await message.answer("❗ Пока ничего не введено. /start", reply_markup=ReplyKeyboardRemove())
        return

    emp = state["employee"]
    today = today_local()
    today_iso = today.isoformat()
    yday_iso = (today - timedelta(days=1)).isoformat()
    period = get_period_key(today)

    agg: dict[str, int] = {}
    for it in state["session"]:
        agg[it["category"]] = agg.get(it["category"], 0) + int(it["added"])
    etg_map = await employee_tg_map()
    agg = await _merge_auto_day_cats(emp, today_iso, agg)
    agg = await enrich_session_agg_from_hub(emp, today_iso, agg, employee_tg_map=etg_map)

    best_cat, best_add = max(agg.items(), key=lambda x: x[1])

    # умумий баҳо (фақат иштирок этган категориялар бўйича)
    today_total = 0
    yday_total = 0
    for cat in agg.keys():
        today_total += await sum_day(today_iso, emp, cat)
        if await day_has_any(yday_iso, emp, cat):
            yday_total += await sum_day(yday_iso, emp, cat)

    if yday_total == 0:
        overall_text = "За вчера данных нет. Сегодня — хороший старт! 💪"
    else:
        overall_delta = today_total - yday_total
        overall_text = f"К вчерашнему: {overall_delta:+d}. {motivational(overall_delta)}"

    tg_id = message.from_user.id if message.from_user else 0

    sent_card = False
    if tg_id:
        try:
            built = await build_report_png_for_user(tg_id, emp, agg)
            if built:
                png, card = built
                await safe_report_send_photo(
                    png,
                    private_fallback=tg_id,
                )
                sent_card = True
        except Exception as e:
            logging.exception("PNG hisobot xato, matn fallback: %s", e)

    if not sent_card:
        lines = [
            f"📅 Дата: {today_iso}",
            f"👤 Сотрудник: {emp}",
            f"🗓 Период (со 2-го числа): {period}",
            "",
        ]
        for cat in CATEGORIES:
            if cat not in agg:
                continue
            added = agg[cat]
            t_sum = await sum_day(today_iso, emp, cat)
            p_sum = await sum_period(period, emp, cat)
            if await day_has_any(yday_iso, emp, cat):
                y_sum = await sum_day(yday_iso, emp, cat)
                delta = t_sum - y_sum
                ytxt = f"{delta:+d}"
            else:
                ytxt = "нет"
            lines.append(f"• {cat}:  +{added}")
            lines.append(f"  Сегодня: {t_sum} | Период: {p_sum} | Вчера: {ytxt}")
        lines.append("")
        lines.append(f"⭐ Сильнейшее направление: {best_cat} (+{best_add})")
        lines.append(f"🔥 Общая оценка: {overall_text}")
        tg_set = tg_ids_for_employee(emp, employee_tg_map=await employee_tg_map())
        if tg_set:
            lines.extend(await build_appendix_lines_async(tg_set, today_iso))
        await safe_report_send(box(lines, title="ЕЖЕДНЕВНЫЙ ОТЧЁТ (ИТОГ)"), private_fallback=tg_id)

    if REPORT_TO_GROUP:
        done_note = "✅ Готово. Отчёт отправлен в группу. Новый отчёт — /start."
    else:
        done_note = (
            f"✅ Готово. Отчёт отправлен в личку администратора "
            f"(ID {REPORT_ADMIN_DM_ID})."
        )
    await message.answer(done_note, reply_markup=ReplyKeyboardRemove())
    user_state.pop(message.from_user.id, None)


@dp.message(lambda m: is_private(m) and m.text in UNDO_TEXTS)
async def undo_btn(message: Message):
    await undo_cmd(message)


# ============================================================
# /me (ходим)
# ============================================================

@dp.message(Command("me"))
async def me_cmd(message: Message):
    if not is_private(message):
        return

    emp = await get_linked_employee(message.from_user.id)
    if not emp:
        await message.answer("Сначала привяжитесь через /link.")
        return

    today = date.today()
    today_iso = today.isoformat()
    yday_iso = (today - timedelta(days=1)).isoformat()
    period = get_period_key(today)

    lines = [
        f"👤 Сотрудник: {emp}",
        f"📅 Сегодня: {today_iso} | Вчера: {yday_iso}",
        f"🗓 Период (со 2-го): {period}",
        ""
    ]

    for cat in CATEGORIES:
        t = await sum_day(today_iso, emp, cat)
        p = await sum_period(period, emp, cat)
        if t == 0 and p == 0:
            continue
        if await day_has_any(yday_iso, emp, cat):
            y = await sum_day(yday_iso, emp, cat)
            d = t - y
            ytxt = f"к вчерашнему {d:+d}"
        else:
            ytxt = "вчера нет"
        lines.append(f"• {cat}: сегодня {t} ({ytxt}) | период {p}")

    await message.answer(box(lines, title="МОЯ СТАТИСТИКА"), parse_mode="HTML")


# ============================================================
# /undo (ходим)
# ============================================================

@dp.message(Command("undo"))
async def undo_cmd(message: Message):
    if not is_private(message):
        return

    emp = await get_linked_employee(message.from_user.id)
    if not emp:
        await message.answer("Сначала привяжитесь через /link.")
        return

    row = await db_fetchone("""
        SELECT id, day, category, value, created_at
        FROM reports
        WHERE tg_id = ?
        ORDER BY created_at DESC
        LIMIT 1
    """, (message.from_user.id,))
    if not row:
        await message.answer("❗ Нет записи для отмены.")
        return

    rid = row["id"]
    cat = row["category"]
    val = row["value"]
    day_iso = row["day"]
    created_at = row["created_at"]

    await db_exec("DELETE FROM reports WHERE id = ?", (rid,))

    st = user_state.get(message.from_user.id)
    if st and st.get("session"):
        for i in range(len(st["session"]) - 1, -1, -1):
            if st["session"][i].get("category") == cat and int(st["session"][i].get("added", -1)) == int(val):
                st["session"].pop(i)
                break

    await message.answer(
        box([f"Отменено: {cat}", f"-{val} | {day_iso}", f"Время: {created_at}"], title="ОТМЕНА ВВОДА"),
        parse_mode="HTML"
    )


# ============================================================
# АДМИН: /status (0 ларсиз, адолатли баҳолаш)
# ============================================================

@dp.message(Command("status"))
async def status_cmd(message: Message):
    if not is_admin(message.from_user.id):
        return

    today = date.today()
    today_iso = today.isoformat()
    period = get_period_key(today)

    # жамоа totals (bugun) — процентил учун
    team_totals = []
    for emp in EMPLOYEES:
        team_totals.append(await sum_day_total(today_iso, emp))

    blocks = []
    blocks.append(f"📅 Дата: {today_iso}")
    blocks.append(f"🗓 Период (со 2-го): {period}")
    blocks.append("")

    # ҳар ходим
    for emp in EMPLOYEES:
        total_today = await sum_day_total(today_iso, emp)
        grade, comment = fair_grade_from_totals(total_today, team_totals)

        # 0 бўлса — умуман чиқармасин десанг, бу ерда continue қиламиз.
        # Сен “0лар кк эмас” дединг — демак total_today==0 бўлса ходимни чиқармаймиз.
        if total_today == 0:
            continue

        # non-zero categories
        lines_emp = []
        for cat in CATEGORIES:
            v = await sum_day(today_iso, emp, cat)
            if v > 0:
                lines_emp.append(f"• {cat}: {v}")

        # strongest cat today
        best_cat = None
        best_val = 0
        for cat in CATEGORIES:
            v = await sum_day(today_iso, emp, cat)
            if v > best_val:
                best_val = v
                best_cat = cat if v > 0 else None

        blocks.append(f"👤 {emp}")
        blocks.append(f"Итого сегодня: {total_today} | Оценка: {grade}")
        if best_cat:
            blocks.append(f"⭐ Сильное направление: {best_cat} ({best_val})")
        blocks.extend(lines_emp)
        blocks.append(f"Комментарий: {comment}")
        blocks.append("")

    if len(blocks) <= 3:
        blocks.append("Пока никто не ввёл данные.")

    await message.answer(box(blocks, title="АДМИН СТАТУС"), parse_mode="HTML")


# ============================================================
# АДМИН: ХАТО ҲИСОБОТНИ ЎЧИРИШ (ИНТЕРАКТИВ) /delete
# ============================================================

@dp.message(Command("delete"))
async def delete_start(message: Message):
    if not is_admin(message.from_user.id):
        return
    if not is_private(message):
        # админга қулай: личкада ишлатсин
        await message.answer("Используйте эту команду в личке: /delete")
        return

    user_state[message.from_user.id] = {
        "admin_delete": {"step": "date_choice"}
    }
    await message.answer("Ошибку за какую дату удаляем?", reply_markup=delete_date_kb())


@dp.message(lambda m: is_private(m) and m.text in DATE_PICK_TEXTS )
async def delete_date_pick(message: Message):
    st = user_state.get(message.from_user.id, {})
    ad = st.get("admin_delete")
    if not ad or ad.get("step") != "date_choice":
        return
    if not is_admin(message.from_user.id):
        return

    if message.text in {BTN_TODAY, "📌 Сегодня"}:
        day_iso = date.today().isoformat()
        ad["day"] = day_iso
        ad["step"] = "employee"
        await message.answer(f"Дата выбрана: {day_iso}\nЧьи данные?", reply_markup=employees_kb(with_all=True))
    elif message.text in {BTN_YDAY, "📌 Вчера"}:
        day_iso = (date.today() - timedelta(days=1)).isoformat()
        ad["day"] = day_iso
        ad["step"] = "employee"
        await message.answer(f"Дата выбрана: {day_iso}\nЧьи данные?", reply_markup=employees_kb(with_all=True))
    else:
        ad["step"] = "date_manual"
        await message.answer("Введите дату (YYYY-MM-DD). Например: 2026-03-02", reply_markup=ReplyKeyboardRemove())


@dp.message(lambda m: is_private(m) and m.text and parse_iso_date(m.text) is not None)
async def delete_date_manual(message: Message):
    st = user_state.get(message.from_user.id, {})
    ad = st.get("admin_delete")
    if not ad or ad.get("step") != "date_manual":
        return
    if not is_admin(message.from_user.id):
        return

    day_iso = parse_iso_date(message.text)
    ad["day"] = day_iso
    ad["step"] = "employee"
    await message.answer(f"Дата выбрана: {day_iso}\nЧьи данные?", reply_markup=employees_kb(with_all=True))


@dp.message(
    lambda m: is_private(m)
    and (m.text in EMPLOYEES or m.text in ALL_EMP_TEXTS)
    and not (m.from_user and m.from_user.id in admin_photo_state)
)
async def delete_employee_pick(message: Message):
    st = user_state.get(message.from_user.id, {})
    ad = st.get("admin_delete")
    if not ad or ad.get("step") != "employee":
        return
    if not is_admin(message.from_user.id):
        return

    ad["employee"] = None if message.text in ALL_EMP_TEXTS else message.text
    ad["step"] = "category"
    await message.answer("Какая категория? (или «Все категории»)", reply_markup=delete_category_kb())


@dp.message(lambda m: is_private(m) and (canonical_category(m.text) in CATEGORIES or m.text in ALL_CAT_TEXTS))
async def delete_category_pick(message: Message):
    st = user_state.get(message.from_user.id, {})
    ad = st.get("admin_delete")
    if not ad or ad.get("step") != "category":
        return
    if not is_admin(message.from_user.id):
        return

    ad["category"] = None if message.text in ALL_CAT_TEXTS else canonical_category(message.text)
    ad["step"] = "confirm"

    day_iso = ad["day"]
    emp = ad["employee"] or "ВСЕ СОТРУДНИКИ"
    cat = ad["category"] or "ВСЕ КАТЕГОРИИ"

    await message.answer(
        box([f"Дата: {day_iso}", f"Сотрудник: {emp}", f"Категория: {cat}", "", "Удалить эти данные?"], title="ПОДТВЕРЖДЕНИЕ УДАЛЕНИЯ"),
        parse_mode="HTML",
        reply_markup=confirm_kb()
    )


@dp.message(lambda m: is_private(m) and m.text in DEL_CONFIRM_TEXTS)
async def delete_confirm(message: Message):
    st = user_state.get(message.from_user.id, {})
    ad = st.get("admin_delete")
    if not ad or ad.get("step") != "confirm":
        return
    if not is_admin(message.from_user.id):
        return

    day_iso = ad["day"]
    emp = ad["employee"]
    cat = ad["category"]

    # Build delete query
    q = "DELETE FROM reports WHERE day = ?"
    params = [day_iso]

    if emp is not None:
        q += " AND employee = ?"
        params.append(emp)
    if cat is not None:
        q += " AND category = ?"
        params.append(cat)

    # count before delete
    count_q = "SELECT COUNT(*) AS c FROM reports WHERE day = ?"
    count_params = [day_iso]
    if emp is not None:
        count_q += " AND employee = ?"
        count_params.append(emp)
    if cat is not None:
        count_q += " AND category = ?"
        count_params.append(cat)

    row = await db_fetchone(count_q, tuple(count_params))
    before = int(row["c"] or 0)

    await db_exec(q, tuple(params))

    await message.answer(
        box([f"Удалено записей: {before}", f"Дата: {day_iso}", f"Сотрудник: {emp or 'ВСЕ'}", f"Категория: {cat or 'ВСЕ'}"], title="ГОТОВО ✅"),
        parse_mode="HTML",
        reply_markup=ReplyKeyboardRemove()
    )
    user_state.pop(message.from_user.id, None)


# ============================================================
# АДМИН: ТЕЗКОР ЎЧИРИШ /del YYYY-MM-DD | Employee | Category/ALL
# ============================================================

@dp.message(Command("del"))
async def del_quick(message: Message):
    if not is_admin(message.from_user.id):
        return
    if not is_private(message):
        await message.answer("Используйте эту команду в личке: /del YYYY-MM-DD | Employee | Category/ALL")
        return

    txt = message.text.replace("/del", "", 1).strip()
    parts = [p.strip() for p in txt.split("|")] if "|" in txt else []
    if len(parts) < 2:
        await message.answer("Формат:\n/del YYYY-MM-DD | Employee | Category/ALL\nПример:\n/del 2026-03-02 | Rajabboev Pulat | Пересчет товаров")
        return

    day_iso = parse_iso_date(parts[0])
    if not day_iso:
        await message.answer("❌ Неверная дата. Нужен формат YYYY-MM-DD.")
        return

    emp = parts[1]
    if emp != "ALL" and emp not in EMPLOYEES:
        await message.answer("❌ Неверный сотрудник. Или напишите ALL.")
        return
    emp_val = None if emp == "ALL" else emp

    cat_val = None
    if len(parts) >= 3:
        cat = parts[2]
        if cat == "ALL":
            cat_val = None
        elif canonical_category(cat) not in CATEGORIES:
            await message.answer("❌ Неверная категория. Или напишите ALL.")
            return
        else:
            cat_val = canonical_category(cat)

    count_q = "SELECT COUNT(*) AS c FROM reports WHERE day = ?"
    count_params = [day_iso]
    if emp_val is not None:
        count_q += " AND employee = ?"
        count_params.append(emp_val)
    if cat_val is not None:
        count_q += " AND category = ?"
        count_params.append(cat_val)

    row = await db_fetchone(count_q, tuple(count_params))
    before = int(row["c"] or 0)

    q = "DELETE FROM reports WHERE day = ?"
    params = [day_iso]
    if emp_val is not None:
        q += " AND employee = ?"
        params.append(emp_val)
    if cat_val is not None:
        q += " AND category = ?"
        params.append(cat_val)

    await db_exec(q, tuple(params))

    await message.answer(
        box([f"Удалено записей: {before}", f"Дата: {day_iso}", f"Сотрудник: {emp}", f"Категория: {parts[2] if len(parts)>=3 else 'ALL'}"], title="БЫСТРОЕ /del ✅"),
        parse_mode="HTML"
    )


# ============================================================
# АДМИН: /report /top /leaders /stats (old)
# ============================================================

@dp.message(Command("report"))
async def report_cmd(message: Message):
    if not is_admin(message.from_user.id):
        return

    parts = message.text.strip().split()
    mode = parts[1].lower() if len(parts) > 1 else "period"

    today = date.today()
    today_iso = today.isoformat()
    yday_iso = (today - timedelta(days=1)).isoformat()
    period = get_period_key(today)

    lines = []
    if mode == "today":
        lines.append(f"ОТЧЁТ: СЕГОДНЯ ({today_iso})")
        for emp in EMPLOYEES:
            total = await sum_day_total(today_iso, emp)
            if total:
                lines.append(f"{emp}: {total}")
    elif mode == "yesterday":
        lines.append(f"ОТЧЁТ: ВЧЕРА ({yday_iso})")
        for emp in EMPLOYEES:
            total = await sum_day_total(yday_iso, emp)
            if total:
                lines.append(f"{emp}: {total}")
    else:
        lines.append(f"ОТЧЁТ: ПЕРИОД (со 2-го числа) [{period}]")
        for emp in EMPLOYEES:
            total = await sum_period_total(period, emp)
            if total:
                lines.append(f"{emp}: {total}")

    if len(lines) == 1:
        lines.append("Пока нет данных.")

    await message.answer(box(lines, title="АДМИН /report"), parse_mode="HTML")


@dp.message(Command("top"))
async def top_cmd(message: Message):
    if not is_admin(message.from_user.id):
        return

    parts = message.text.strip().split()
    mode = parts[1].lower() if len(parts) > 1 else "period"

    today = date.today()
    today_iso = today.isoformat()
    yday_iso = (today - timedelta(days=1)).isoformat()
    period = get_period_key(today)

    totals = []
    if mode == "today":
        key = f"СЕГОДНЯ {today_iso}"
        for emp in EMPLOYEES:
            totals.append((emp, await sum_day_total(today_iso, emp)))
    elif mode == "yesterday":
        key = f"ВЧЕРА {yday_iso}"
        for emp in EMPLOYEES:
            totals.append((emp, await sum_day_total(yday_iso, emp)))
    else:
        key = f"ПЕРИОД {period}"
        for emp in EMPLOYEES:
            totals.append((emp, await sum_period_total(period, emp)))

    totals = sorted(totals, key=lambda x: x[1], reverse=True)
    top5 = totals[:5]
    bottom5 = list(reversed(totals[-5:]))

    lines = [f"РЕЙТИНГ ({key})", ""]
    lines.append("🏆 ТОП 5:")
    for i, (emp, v) in enumerate(top5, 1):
        lines.append(f"{i}) {emp}: {v}")

    lines.append("")
    lines.append("🙂 ПОДДЕРЖКА (Bottom 5):")
    for i, (emp, v) in enumerate(bottom5, 1):
        lines.append(f"{i}) {emp}: {v}")

    lines.append("")
    lines.append("Комментарий: низкий результат — не значит «плохо». Цель: стабильный рост 🤝")

    await message.answer(box(lines, title="АДМИН /top"), parse_mode="HTML")


@dp.message(Command("ranking"))
async def ranking_cmd(message: Message):
    if not is_admin(message.from_user.id):
        return

    parts = (message.text or "").strip().split()
    force = "--force" in parts or "-f" in parts
    mode = next((p for p in parts[1:] if not p.startswith("-")), "yesterday").lower()

    if mode in ("today", "bugun"):
        day_iso = today_local().isoformat()
    elif mode in ("yesterday", "kecha"):
        day_iso = (today_local() - timedelta(days=1)).isoformat()
    else:
        day_iso = mode

    try:
        date.fromisoformat(day_iso)
    except ValueError:
        await message.answer(
            "Формат:\n/ranking yesterday\n/ranking today\n/ranking 2026-05-29\n/ranking yesterday --force"
        )
        return

    try:
        sent = await broadcast_daily_ranking(day_iso, force=force)
    except Exception as e:
        logging.exception("Admin ranking xato")
        await message.answer(f"❌ Ошибка: {html.escape(str(e))}", parse_mode="HTML")
        return

    if sent:
        await message.answer(f"✅ Рейтинг отправлен: {day_iso} → chat {ranking_chat_id()}")
    else:
        await message.answer(f"ℹ️ Рейтинг за {day_iso} уже отправлен (повторите с --force).")


@dp.message(Command("leaders"))
async def leaders_cmd(message: Message):
    if not is_admin(message.from_user.id):
        return

    parts = message.text.strip().split()
    mode = parts[1].lower() if len(parts) > 1 else "period"

    today = date.today()
    today_iso = today.isoformat()
    period = get_period_key(today)

    lines = []
    if mode == "today":
        lines.append(f"ЛИДЕРЫ: СЕГОДНЯ ({today_iso})")
        for cat in CATEGORIES:
            best_emp, best_val = "—", 0
            for emp in EMPLOYEES:
                v = await sum_day(today_iso, emp, cat)
                if v > best_val:
                    best_val, best_emp = v, emp
            lines.append(f"{cat}: {best_emp} ({best_val})" if best_val > 0 else f"{cat}: —")
    else:
        lines.append(f"ЛИДЕРЫ: ПЕРИОД (со 2-го числа) [{period}]")
        for cat in CATEGORIES:
            best_emp, best_val = "—", 0
            for emp in EMPLOYEES:
                v = await sum_period(period, emp, cat)
                if v > best_val:
                    best_val, best_emp = v, emp
            lines.append(f"{cat}: {best_emp} ({best_val})" if best_val > 0 else f"{cat}: —")

    await message.answer(box(lines, title="АДМИН /leaders"), parse_mode="HTML")


@dp.message(Command("stats"))
async def stats_cmd(message: Message):
    if not is_admin(message.from_user.id):
        return

    today = date.today()
    today_iso = today.isoformat()
    yday_iso = (today - timedelta(days=1)).isoformat()
    period = get_period_key(today)

    totals = [(emp, await sum_period_total(period, emp)) for emp in EMPLOYEES]
    totals_sorted = sorted(totals, key=lambda x: x[1], reverse=True)

    strong_lines = []
    for emp in EMPLOYEES:
        best_cat, best_val = None, 0
        for cat in CATEGORIES:
            v = await sum_period(period, emp, cat)
            if v > best_val:
                best_val, best_cat = v, cat
        if best_val > 0:
            strong_lines.append(f"{emp}: {best_cat} ({best_val})")

    lines = [
        f"Период (со 2-го числа): {period}",
        f"Сегодня: {today_iso} | Вчера: {yday_iso}",
        ""
    ]
    lines.append("📌 Итого за период (Top 10):")
    for i, (emp, v) in enumerate(totals_sorted[:10], 1):
        lines.append(f"{i}) {emp}: {v}")

    lines.append("")
    lines.append("⭐ Кто в чём силён (период):")
    lines.extend(strong_lines if strong_lines else ["Пока нет данных."])

    await message.answer(box(lines, title="АДМИН /stats"), parse_mode="HTML")


# ============================================================
# АДМИН: RESET + PLAN
# ============================================================

@dp.message(Command("import", "importpaste"))
async def import_metrics_cmd(message: Message):
    """Admin: показатели из группыni DB ga kiritish (period oxirigacha saqlanadi)."""
    if not is_private(message) or not is_admin(message.from_user.id):
        return
    uid = message.from_user.id if message.from_user else 0
    cmd = (message.text or "").split()[0].lower()
    body = (message.text or "").strip()
    if cmd.startswith("/import"):
        body = body.split(maxsplit=1)[1] if " " in body else ""

    if not body.strip():
        await message.answer(
            "📥 <b>Импорт</b> — показатели группы\n\n"
            "Каждая строка (один формат):\n"
            "<code>2026-06-03|Mustafoev Abdullo|Приход|12</code>\n"
            "<code>03.06.2026  Ruziboev Sindor  Перемещение  +10</code>\n\n"
            "Или отправьте CSV-файл (.csv).\n"
            "Или пришлите текст сюда: <code>/importpaste</code> + текст.",
            parse_mode="HTML",
            reply_markup=await keyboard_for_user(uid),
        )
        return

    rows, errs = parse_import_text(
        body,
        employees=EMPLOYEES,
        categories=CATEGORIES,
        default_day=today_local().isoformat(),
    )
    if not rows:
        await message.answer(
            "❌ Импорт не выполнен.\n" + "\n".join(errs[:15]),
            parse_mode="HTML",
        )
        return
    n = await insert_import_rows(db_exec, rows, tg_id=uid)
    summary = f"✅ Внесено записей: {n}."
    if errs:
        summary += f"\n⚠️ Ошибок: {len(errs)}:\n" + "\n".join(errs[:10])
    await message.answer(summary, reply_markup=await keyboard_for_user(uid))


@dp.message(lambda m: is_private(m) and m.document and is_admin(m.from_user.id))
async def import_metrics_file(message: Message):
    doc = message.document
    if not doc:
        return
    fname = (doc.file_name or "").lower()
    if fname.endswith(".json"):
        await _restore_backup_document(message, doc)
        return
    if not fname.endswith(".csv"):
        return
    uid = message.from_user.id if message.from_user else 0
    try:
        f = await bot.get_file(doc.file_id)
        buf = BytesIO()
        await bot.download_file(f.file_path, buf)
        rows, errs = parse_import_csv_bytes(
            buf.getvalue(),
            employees=EMPLOYEES,
            categories=CATEGORIES,
            default_day=today_local().isoformat(),
        )
        if not rows:
            await message.answer("❌ Ошибка импорта CSV.\n" + "\n".join(errs[:12]))
            return
        n = await insert_import_rows(db_exec, rows, tg_id=uid)
        msg = f"✅ CSV: внесено записей: {n}."
        if errs:
            msg += f"\n⚠️ Ошибок: {len(errs)}."
        await message.answer(msg, reply_markup=await keyboard_for_user(uid))
    except Exception as e:
        logging.exception("import csv")
        await message.answer(f"❌ Ошибка CSV: {html.escape(str(e))}", parse_mode="HTML")


@dp.message(Command("kirit", "forward"))
async def kirit_help_cmd(message: Message):
    """Admin: hisobot yuborish — bot o'zi kiritadi."""
    if not is_private(message) or not is_admin(message.from_user.id):
        return
    uid = message.from_user.id if message.from_user else 0
    await message.answer(
        "📥 <b>Отправьте отчёт</b>\n\n"
        "Перешлите карточки из группы <b>в этот чат</b> (forward или обычным сообщением).\n"
        "Каждое сообщение <b>сразу попадает в БД</b> — /forwarddone не нужен.\n\n"
        "• Карточки Ombor, omborga, yuk, sklad, ishxona\n"
        "• Категория: <code>2026-06-03|Ism|Приход|12</code>\n\n"
        "Проверка: /hubtoday · /backup",
        parse_mode="HTML",
        reply_markup=await keyboard_for_user(uid),
    )


@dp.message(_admin_auto_intake_filter)
async def admin_auto_report_intake(message: Message):
    """Admin shaxsiy chatga yuborgan hisobotlarni avtomatik kiritish."""
    uid = message.from_user.id if message.from_user else 0
    text = (message.text or message.caption or "").strip()
    if not text:
        return

    fallback_day = forward_message_day(message)
    if not fallback_day and message.date:
        fallback_day = message.date.date().isoformat()

    hub_items = parse_forward_text(
        text, employees=EMPLOYEES, fallback_day=fallback_day
    )
    if hub_items:
        merged = await _save_hub_items(hub_items)
        lines = ["✅ <b>Сохранено</b> (другие боты):"]
        for row in merged[:6]:
            label = BOT_LABELS.get(row["bot_key"], row["bot_key"])
            lines.append(f"• {row['employee']} · {label} · {row['day']}")
        if len(merged) > 6:
            lines.append(f"… +{len(merged) - 6}")
        await message.answer(
            "\n".join(lines),
            parse_mode="HTML",
            reply_markup=await keyboard_for_user(uid),
        )
        return

    cat_rows, cat_errs = parse_import_text(
        text,
        employees=EMPLOYEES,
        categories=CATEGORIES,
        default_day=fallback_day or today_local().isoformat(),
    )
    if cat_rows:
        n = await insert_import_rows(db_exec, cat_rows, tg_id=uid)
        msg = f"✅ <b>Категория:</b> внесено записей: {n}."
        if cat_errs:
            msg += f"\n⚠️ Пропущено строк: {len(cat_errs)}."
        await message.answer(
            msg,
            parse_mode="HTML",
            reply_markup=await keyboard_for_user(uid),
        )
        return

    if len(text) >= 30:
        await message.answer(
            forward_reject_hint(text, had_day=bool(fallback_day)),
            parse_mode="HTML",
        )


@dp.message(Command("reset_today"))
async def reset_today(message: Message):
    if not is_admin(message.from_user.id):
        return
    today_iso = date.today().isoformat()
    await db_exec("DELETE FROM reports WHERE day = ?", (today_iso,))
    await message.answer(box([f"Сегодня: {today_iso}", "Данные обнулены ✅"], title="RESET TODAY"), parse_mode="HTML")

@dp.message(Command("reset_yesterday"))
async def reset_yesterday(message: Message):
    if not is_admin(message.from_user.id):
        return
    yday_iso = (date.today() - timedelta(days=1)).isoformat()
    await db_exec("DELETE FROM reports WHERE day = ?", (yday_iso,))
    await message.answer(box([f"Вчера: {yday_iso}", "Данные обнулены ✅"], title="RESET YESTERDAY"), parse_mode="HTML")

@dp.message(Command("reset_period"))
async def reset_period(message: Message):
    if not is_admin(message.from_user.id):
        return
    period = get_period_key(date.today())
    await db_exec("DELETE FROM reports WHERE period = ?", (period,))
    await message.answer(box([f"Период: {period}", "Данные обнулены ✅"], title="RESET PERIOD"), parse_mode="HTML")

@dp.message(Command("reset_all"))
async def reset_all(message: Message):
    if not is_admin(message.from_user.id):
        return
    await db_exec("DELETE FROM reports")
    await message.answer(box(["Все данные удалены ✅"], title="RESET ALL"), parse_mode="HTML")


@dp.message(Command("setplan"))
async def setplan_cmd(message: Message):
    if not is_admin(message.from_user.id):
        return

    txt = message.text.replace("/setplan", "", 1).strip()
    parts = [p.strip() for p in txt.split("|")] if "|" in txt else []
    if len(parts) != 3:
        await message.answer(
            "Формат:\n<b>/setplan Employee | Category | Plan</b>\n"
            "Пример:\n<b>/setplan Ravshanov Oxunjon | Фото ТМЦ | 120</b>",
            parse_mode="HTML"
        )
        return

    emp, cat, plan_str = parts
    if emp not in EMPLOYEES:
        await message.answer("❌ Неверный сотрудник (только из списка).")
        return
    cat = canonical_category(cat)
    if cat not in CATEGORIES:
        await message.answer("❌ Неверная категория (только из списка).")
        return
    if not plan_str.isdigit():
        await message.answer("❌ План должен быть числом.")
        return

    plan_val = int(plan_str)
    period = get_period_key(date.today())

    await db_exec("""
        INSERT OR REPLACE INTO monthly_plans(period, employee, category, plan_value)
        VALUES (?,?,?,?)
    """, (period, emp, cat, plan_val))

    await message.answer(
        box([f"Период: {period}", f"{emp}", f"{cat}", f"План = {plan_val}"], title="PLAN SET"),
        parse_mode="HTML"
    )


# ============================================================
# Admin: tizim holati
# ============================================================

@dp.message(Command("status_system", "tizim"))
async def admin_status_cmd(message: Message):
    if not is_private(message):
        return
    if not is_admin(message.from_user.id):
        await message.answer(
            f"Только для администратора.\nВаш ID: <code>{message.from_user.id}</code>\n"
            "Добавьте его в ADMIN_IDS на Railway.",
            parse_mode="HTML",
        )
        return
    uid = message.from_user.id if message.from_user else 0
    await handle_admin_status(message, bot, reply_markup=await keyboard_for_user(uid))


@dp.message(lambda m: is_private(m) and m.text in {BTN_ADMIN_STATUS, "📊 Tizim holati"})
async def admin_status_btn(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer(
            f"Только для администратора.\nВаш ID: <code>{message.from_user.id}</code>",
            parse_mode="HTML",
        )
        return
    uid = message.from_user.id if message.from_user else 0
    await handle_admin_status(message, bot, reply_markup=await keyboard_for_user(uid))


@dp.message(lambda m: is_private(m) and m.text in {BTN_ANALYTICS, "📈 Kaizen tahlil"})
@dp.message(Command("analytics"))
@dp.message(Command("kaizen"))
async def analytics_btn(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer(
            f"Только для администратора.\nВаш ID: <code>{message.from_user.id}</code>",
            parse_mode="HTML",
        )
        return
    url = analytics_dashboard_url()
    if not url:
        await message.answer(
            "📈 Нет URL аналитики.\n"
            "Railway: задайте <code>RAILWAY_PUBLIC_DOMAIN</code> или <code>YORDAMCHI_HUB_URL</code>\n"
            "и <code>YORDAMCHI_HUB_SECRET</code>.",
            parse_mode="HTML",
        )
        return
    uid = message.from_user.id if message.from_user else 0
    await message.answer(
        "📈 <b>Панель анализа Kaizen</b>\n\n"
        "Откройте в браузере (только вы — секретная ссылка):\n"
        f"<a href=\"{html.escape(url)}\">{html.escape(url)}</a>\n\n"
        "• Матрица смены — каждый сотрудник × роль\n"
        "• 4 диаграммы (тренд, рейтинг, Pareto, роли)\n"
        "• Kaizen: PDCA · Muda · охват ролей · действия A/B/C\n"
        "• Рейтинг за период · коучинг по сотрудникам",
        parse_mode="HTML",
        disable_web_page_preview=False,
        reply_markup=await keyboard_for_user(uid),
    )


@dp.message(Command("live", "jonli"))
async def live_dashboard_cmd(message: Message):
    """Guruh va shaxsiy chat: jonli holat Web App."""
    url = live_dashboard_url()
    if not url:
        await message.answer(
            "📊 Нет URL живой панели.\n"
            "Railway: <code>RAILWAY_PUBLIC_DOMAIN</code> или <code>YORDAMCHI_HUB_URL</code>",
            parse_mode="HTML",
        )
        return
    kb = _live_dashboard_kb(url, in_group=_is_group_chat(message.chat))
    await message.answer(
        "📊 <b>Склад — живое состояние</b>\n\n"
        "Кто сейчас работает в Места хр, Приход, Пересчет, Юк или на рейсе — "
        "всё на одной панели.",
        parse_mode="HTML",
        reply_markup=kb,
    )


def _is_group_chat(chat) -> bool:
    t = getattr(chat, "type", None)
    return str(t) in ("group", "supergroup") or getattr(t, "value", str(t)) in ("group", "supergroup")


def _live_dashboard_kb(url: str, *, in_group: bool = False) -> InlineKeyboardMarkup:
    # Guruhda web_app tugmasi BUTTON_TYPE_INVALID — faqat URL ishlaydi
    if in_group:
        btn = InlineKeyboardButton(text="📊 Живое состояние", url=url)
    else:
        btn = InlineKeyboardButton(text="📊 Живое состояние", web_app=WebAppInfo(url=url))
    return InlineKeyboardMarkup(inline_keyboard=[[btn]])


@dp.message(Command("pinlive"))
async def pin_live_dashboard(message: Message, bot: Bot):
    """Admin: guruhda pin qilingan jonli holat tugmasi."""
    if not is_admin(message.from_user.id):
        return
    if is_private(message):
        await message.answer("Эта команда только для группы.")
        return
    url = live_dashboard_url()
    if not url:
        await message.answer("Нет URL живой панели — проверьте RAILWAY_PUBLIC_DOMAIN.")
        return
    sent = await bot.send_message(
        message.chat.id,
        "📊 <b>Склад — живое состояние</b>\n\n"
        "Кто сейчас работает — Места хр, Приход, Пересчет, Юк, рейс.\n"
        "Нажмите кнопку 👇",
        parse_mode="HTML",
        reply_markup=_live_dashboard_kb(url, in_group=True),
    )
    try:
        await bot.pin_chat_message(message.chat.id, sent.message_id, disable_notification=True)
        from active_sessions import set_hub_meta

        set_hub_meta("live_pin_msg_id", str(sent.message_id))
        await message.answer("✅ Сообщение живого состояния закреплено.")
    except Exception as exc:
        await message.answer(
            f"Сообщение отправлено. Для закрепления дайте боту права админа и «Pin messages».\n<code>{exc}</code>",
            parse_mode="HTML",
        )


@dp.message(Command("livemenu"))
async def live_menu_setup(message: Message, bot: Bot):
    """Admin: guruh buyruqlari va (mumkin bo'lsa) menu tugmasini yangilash."""
    if not is_admin(message.from_user.id):
        return
    await setup_live_webapp_menus(bot)
    url = live_dashboard_url()
    kb = _live_dashboard_kb(url, in_group=_is_group_chat(message.chat)) if url else None
    text = (
        "✅ <b>Живое состояние настроено</b>\n\n"
        "• В группе нажмите <code>/</code> → выберите <b>/live</b>\n"
        "• Или напишите <code>/live</code>\n"
        "• Закреплённое сообщение сверху — откройте прокруткой\n\n"
        "<i>Кнопка меню внизу видна только в личке с ботом "
        "(правило Telegram).</i>"
    )
    await message.answer(text, parse_mode="HTML", reply_markup=kb)


async def ensure_group_live_dashboard_pin(bot: Bot, *, force: bool = False) -> None:
    """Guruhga bir marta jonli holat tugmasini pin qiladi."""
    from active_sessions import get_hub_meta, set_hub_meta

    if not GROUP_ID:
        return
    if force:
        set_hub_meta("live_pin_msg_id", "")
    elif get_hub_meta("live_pin_msg_id"):
        return
    url = live_dashboard_url()
    if not url:
        return
    try:
        sent = await bot.send_message(
            GROUP_ID,
            "📊 <b>Склад — живое состояние</b>\n\n"
            "Кто сейчас работает в Места хр, Приход, Пересчет, Юк или на рейсе — "
            "нажмите кнопку 👇",
            parse_mode="HTML",
            reply_markup=_live_dashboard_kb(url, in_group=True),
        )
        try:
            await bot.pin_chat_message(GROUP_ID, sent.message_id, disable_notification=True)
        except Exception:
            logging.warning("Pin ruxsati yo'q — xabar yuborildi, pin qilinmadi")
        set_hub_meta("live_pin_msg_id", str(sent.message_id))
        logging.info("Live dashboard group msg %s (chat=%s)", sent.message_id, GROUP_ID)
    except Exception:
        logging.exception("Live dashboard group pin failed")


async def register_live_bot_commands(bot: Bot) -> None:
    """Guruhda / tugmasida /live ko'rinsin."""
    cmds = [
        BotCommand(command="live", description="📊 Живая панель"),
        BotCommand(command="jonli", description="📊 Живое состояние"),
    ]
    try:
        await bot.set_my_commands(cmds, scope=BotCommandScopeAllGroupChats())
        logging.info("Bot commands: all group chats")
    except Exception:
        logging.exception("set_my_commands all groups xato")
    if GROUP_ID:
        try:
            await bot.set_my_commands(cmds, scope=BotCommandScopeChat(chat_id=GROUP_ID))
            logging.info("Bot commands: warehouse group %s", GROUP_ID)
        except Exception:
            logging.exception("set_my_commands group chat xato")


async def setup_live_webapp_menus(bot: Bot) -> None:
    """Shaxsiy chat va default menu — guruhda pastdagi tugma faqat bot profili orqali."""
    url = live_dashboard_url()
    if not url:
        return
    menu = MenuButtonWebApp(text="📊 Живое состояние", web_app=WebAppInfo(url=url))
    try:
        await bot.set_chat_menu_button(menu_button=menu)
        logging.info("Default menu Web App: %s", url)
    except Exception:
        logging.exception("Default menu Web App o'rnatilmadi")
    await register_live_bot_commands(bot)
    # Guruhga avtomatik xabar/pin YO'Q — faqat admin /pinlive yuborganida


@dp.message(Command("botdebug"))
async def botdebug_cmd(message: Message):
    """Admin debug: har bir xodim bo‘yicha qaysi botlar qancha vaqt/ochko berayotganini ko‘rsatadi."""
    if not is_private(message):
        return
    if not is_admin(message.from_user.id):
        await message.answer(
            f"Только для администратора.\nВаш ID: <code>{message.from_user.id}</code>",
            parse_mode="HTML",
        )
        return

    args = (message.text or "").strip().split()[1:]
    mode = "period"  # period | today | yesterday
    period = None
    target_emp: str | None = None

    ref = today_local()
    day_iso: str | None = None

    for a in args:
        aa = (a or "").strip()
        al = aa.lower()
        if al in {"today", "bugun"}:
            mode = "today"
            day_iso = ref.isoformat()
        elif al in {"yesterday", "kecha"}:
            mode = "yesterday"
            day_iso = (ref - timedelta(days=1)).isoformat()
        elif al in {"period"}:
            mode = "period"
        elif len(aa) == 7 and aa[4] == "-" and aa[:4].isdigit() and aa[5:].isdigit():
            mode = "period"
            period = aa
        elif aa in EMPLOYEES:
            target_emp = aa

    if mode == "period":
        if not period:
            period = get_period_key(ref)
        y, m = map(int, period.split("-"))
        d0 = date(y, m, 2)
        days = []
        d = d0
        while d <= ref:
            days.append(d.isoformat())
            d += timedelta(days=1)
        title = f"BOT DEBUG (Pериод {period})"
    else:
        assert day_iso
        days = [day_iso]
        title = f"BOT DEBUG ({mode.upper()}: {day_iso})"

    etg_map = await employee_tg_map()
    emps = ranking_employees(EMPLOYEES)
    if target_emp:
        emps = [target_emp] if target_emp in emps else []

    if not emps:
        await message.answer("Сотрудник не найден (нет в списке рейтинга).")
        return

    lines: list[str] = [
        title,
        f"Ref: {ref.isoformat()} · Kunlar: {len(days)}",
        "",
    ]

    for emp in emps:
        tg_set = tg_ids_for_employee(emp, employee_tg_map=etg_map)
        tg_label = ", ".join(str(t) for t in sorted(tg_set)) if tg_set else "—"

        if mode == "period":
            cat_total = await sum_period_total(period, emp)
        else:
            cat_total = await sum_day_total(day_iso, emp)

        bot_events_count = {k: 0 for k in BOT_ORDER}
        bot_points_by_key = {k: 0 for k in BOT_ORDER}
        work_sec_by_key = {k: 0 for k in BOT_ORDER}

        bot_pts_total = 0
        bot_work_sec_total = 0
        last_day_by_key: dict[str, str | None] = {k: None for k in BOT_ORDER}

        if tg_set:
            for day in days:
                ev = await fetch_merged_latest_by_bot(tg_set, day)
                for key in BOT_ORDER:
                    if key in ev:
                        bot_events_count[key] += 1
                        sc, ws = score_bot_summary(key, ev[key])
                        bot_points_by_key[key] += sc
                        work_sec_by_key[key] += ws
                        bot_pts_total += sc
                        bot_work_sec_total += ws
                        last_day_by_key[key] = day

        lines.append(f"👤 {emp} · tg_id: {tg_label}")
        lines.append(f"  Категория: +{cat_total} | Bot: +{bot_pts_total} | ⏱ { _fmt_clock(bot_work_sec_total)}")
        for key in BOT_ORDER:
            label = BOT_LABELS.get(key, key)
            cnt = bot_events_count[key]
            if cnt == 0:
                lines.append(f"  • {label}: нет события")
            else:
                lines.append(
                    f"  • {label}: {cnt}×, +{bot_points_by_key[key]} баллов, ⏱ { _fmt_clock(work_sec_by_key[key])}"
                    f" (последнее: {last_day_by_key[key]})"
                )
        lines.append("")

    uid = message.from_user.id if message.from_user else 0
    await message.answer(
        box(lines, title="BOT DEBUG"),
        parse_mode="HTML",
        reply_markup=await keyboard_for_user(uid),
    )


def _tg_to_employee_name(tg_id: int, etg_map: dict[str, int]) -> str:
    for emp, tid in etg_map.items():
        if int(tid) == int(tg_id):
            return emp
    if tg_id in TG_EMPLOYEE:
        return TG_EMPLOYEE[tg_id]
    return "?"


async def _restore_backup_document(message: Message, doc) -> None:
    uid = message.from_user.id if message.from_user else 0
    await message.answer("⏳ Восстанавливаю JSON-резерв…")
    try:
        f = await bot.get_file(doc.file_id)
        buf = BytesIO()
        await bot.download_file(f.file_path, buf)
        tmp = os.path.join(os.path.dirname(DB_PATH) or ".", "_restore_upload.json")
        with open(tmp, "wb") as out:
            out.write(buf.getvalue())
        res = await asyncio.to_thread(
            restore_all_from_json, DB_PATH, tmp, replace=True
        )
        try:
            os.remove(tmp)
        except OSError:
            pass
        counts = res.get("counts_source") or {}
        lines = ["✅ Резерв восстановлен (replace)."]
        for key in ("reports", "hub", "links"):
            block = res.get(key) or {}
            if block.get("inserted"):
                lines.append(f"  • {key}: {block['inserted']}")
        if counts:
            lines.append(f"Итого: {counts}")
        await message.answer(
            "\n".join(lines),
            reply_markup=await keyboard_for_user(uid),
        )
    except Exception as e:
        logging.exception("restore backup json")
        await message.answer(
            f"❌ Ошибка восстановления: {html.escape(str(e))}",
            parse_mode="HTML",
            reply_markup=await keyboard_for_user(uid),
        )


@dp.message(Command("syncdata"))
async def syncdata_cmd(message: Message):
    """Admin: baseline ma'lumotlarni DB ga merge (mavjud yozuvlar saqlanadi)."""
    if not is_private(message) or not is_admin(message.from_user.id):
        return
    uid = message.from_user.id if message.from_user else 0
    await message.answer("⏳ Синхронизирую данные…")
    try:
        from baseline_restore import ensure_baseline_restored
        from analytics_queries import db_snapshot

        before = db_snapshot()
        res = await asyncio.to_thread(ensure_baseline_restored, DB_PATH)
        after = db_snapshot()
        lines = [
            "✅ <b>Данные синхронизированы</b>",
            f"Отчёты: {before['reports']} → {after['reports']}",
            f"Hub: {before['hub_events']} → {after['hub_events']}",
            f"Активные дни: {after['active_days']}",
        ]
        if res.get("skipped"):
            lines.append("ℹ️ БД достаточна — слияние пропущено")
        elif res.get("merged"):
            lines.append("♻️ Существующие записи сохранены, недостающие добавлены")
        url = analytics_dashboard_url()
        if url:
            lines.append(f'\n📈 <a href="{html.escape(url)}">Analytics panel</a>')
        await message.answer(
            "\n".join(lines),
            parse_mode="HTML",
            reply_markup=await keyboard_for_user(uid),
        )
    except Exception as e:
        logging.exception("syncdata")
        await message.answer(f"❌ Ошибка: {html.escape(str(e))}", parse_mode="HTML")


@dp.message(Command("repairhub"))
async def repairhub_cmd(message: Message):
    """Admin: hub 0 soniya / noto'g'ri merge tuzatish."""
    if not is_private(message) or not is_admin(message.from_user.id):
        return
    uid = message.from_user.id if message.from_user else 0
    await message.answer("⏳ Пересобираю hub…")
    try:
        from hub_repair import repair_hub_db

        fixes = await asyncio.to_thread(repair_hub_db, DB_PATH, apply=True)
        days_n, sync_n = await replay_hub_categories_all_days()
        if not fixes:
            await message.answer(
                f"✅ Hub: записей для исправления нет.\n"
                f"📋 Reports перезаписаны: {days_n} дн. · {sync_n} сотрудник-дней.",
                reply_markup=await keyboard_for_user(uid),
            )
            return
        lines = [f"✅ Hub исправлен: групп {len(fixes)}"]
        for fx in fixes[:8]:
            lines.append(
                f"• {fx['day']} tg={fx['tg_id']} {fx['bot_key']}"
            )
        if len(fixes) > 8:
            lines.append(f"… +{len(fixes) - 8}")
        lines.append(f"📋 Reports: {days_n} дн. · {sync_n} сотрудник-дней обновлено")
        await message.answer(
            "\n".join(lines),
            reply_markup=await keyboard_for_user(uid),
        )
    except Exception as e:
        logging.exception("repairhub")
        await message.answer(
            f"❌ Ошибка repairhub: {html.escape(str(e))}",
            parse_mode="HTML",
            reply_markup=await keyboard_for_user(uid),
        )


@dp.message(Command("backup"))
async def backup_cmd(message: Message):
    """Admin: barcha hisobotlar va hub eventlar zaxirasi (Telegram fayl)."""
    if not is_private(message):
        return
    if not is_admin(message.from_user.id):
        await message.answer(
            f"Только для администратора.\nВаш ID: <code>{message.from_user.id}</code>",
            parse_mode="HTML",
        )
        return

    await message.answer("⏳ Готовлю резерв…")
    try:
        payload = export_payload(DB_PATH)
        counts = payload.get("counts", {})
        stamp = datetime.now(TZ).strftime("%Y%m%d_%H%M%S")
        files = [
            (f"backup_{stamp}.json", payload_to_json_bytes(payload)),
            (f"reports_{stamp}.csv", payload_to_reports_csv(payload)),
            (f"summary_{stamp}.csv", payload_to_summary_csv(payload)),
            (f"hub_events_{stamp}.csv", payload_to_hub_csv(payload)),
        ]
        for name, data in files:
            await message.answer_document(
                BufferedInputFile(data, filename=name),
                caption=name,
            )
        lines = [
            "✅ Резерв готов",
            f"DB: <code>{html.escape(DB_PATH)}</code>",
            "",
            "Записи таблиц:",
        ]
        for t, c in counts.items():
            lines.append(f"  • {t}: {c}")
        lines.append("")
        lines.append("Сохраните эти файлы до деплоя.")
        lines.append("Восстановление: отправьте backup JSON в этот чат или /repairhub")
        uid = message.from_user.id if message.from_user else 0
        await message.answer(
            "\n".join(lines),
            parse_mode="HTML",
            reply_markup=await keyboard_for_user(uid),
        )
    except Exception as e:
        logging.exception("backup_cmd")
        uid = message.from_user.id if message.from_user else 0
        await message.answer(
            f"❌ Ошибка резерва: {html.escape(str(e))}",
            parse_mode="HTML",
            reply_markup=await keyboard_for_user(uid),
        )


@dp.message(Command("hubtoday"))
async def hubtoday_cmd(message: Message):
    """Admin: bugungi hub eventlar va tg_id → xodim."""
    if not is_private(message):
        return
    if not is_admin(message.from_user.id):
        await message.answer(
            f"Только для администратора.\nВаш ID: <code>{message.from_user.id}</code>",
            parse_mode="HTML",
        )
        return

    args = (message.text or "").strip().split()[1:]
    day = today_local().isoformat()
    for a in args:
        if len(a) == 10 and a[4] == "-" and a[7] == "-":
            day = a
            break

    etg_map = await employee_tg_map()
    events = await hub_events_for_day(day, limit=60)
    lines: list[str] = [
        f"HUB СЕГОДНЯ · {day}",
        f"Всего записей: {len(events)} (последние 60)",
        "",
    ]
    if not events:
        lines.append("Нет событий — проверьте YORDAMCHI_HUB_URL+SECRET в рабочих ботах.")
    else:
        for ev in events:
            tid = ev["tg_id"]
            emp = _tg_to_employee_name(tid, etg_map)
            label = BOT_LABELS.get(ev["bot_key"], ev["bot_key"])
            summ = (ev["summary"] or "")[:72]
            lines.append(
                f"• {label} · tg {tid} ({emp})\n  {summ} · {ev['created_at']}"
            )

    lines.append("")
    lines.append("Сотрудник → tg_id (рейтинг):")
    for emp in ranking_employees(EMPLOYEES):
        tgs = tg_ids_for_employee(emp, employee_tg_map=etg_map)
        lines.append(f"  {emp}: {', '.join(str(t) for t in sorted(tgs)) or '—'}")

    uid = message.from_user.id if message.from_user else 0
    await message.answer(
        box(lines, title="HUB TODAY"),
        parse_mode="HTML",
        reply_markup=await keyboard_for_user(uid),
    )


@dp.message(Command("synccategories"))
async def sync_categories_cmd(message: Message):
    """Admin: hub mesta/pereschet → reports (kun yoki barcha kunlar)."""
    if not is_private(message) or not is_admin(message.from_user.id):
        return
    args = (message.text or "").strip().split()[1:]
    uid = message.from_user.id if message.from_user else 0
    if args and args[0].lower() in ("all", "hamma", "barcha", "*"):
        days_n, sync_n = await replay_hub_categories_all_days()
        await message.answer(
            f"✅ Все дни: {days_n} дн. · {sync_n} сотрудник-дней — "
            f"Места хр / Пересчет / Приход / Маркеровка записаны в reports.",
            reply_markup=await keyboard_for_user(uid),
        )
        return
    day = today_local().isoformat()
    for a in args:
        if len(a) == 10 and a[4] == "-" and a[7] == "-":
            day = a
            break
    n = await replay_hub_categories_for_day(day)
    await message.answer(
        f"✅ {day}: {n} сотр. — Места хр / Пересчет / Приход / Маркеровка записаны в reports.",
        reply_markup=await keyboard_for_user(uid),
    )


@dp.message(lambda m: is_private(m) and m.text in {BTN_RANKING, "🏆 Reyting"})
async def ranking_btn(message: Message):
    if not is_admin(message.from_user.id):
        await message.answer(
            f"Только для администратора.\nВаш ID: <code>{message.from_user.id}</code>",
            parse_mode="HTML",
        )
        return
    day_iso = today_local().isoformat()
    try:
        await broadcast_daily_ranking(day_iso, force=True)
        period = get_period_key(today_local())
        uid = message.from_user.id if message.from_user else 0
        await message.answer(
            f"✅ Рейтинг за период отправлен: {period} · {day_iso}",
            reply_markup=await keyboard_for_user(uid),
        )
    except Exception as e:
        logging.exception("Reyting tugmasi xato")
        uid = message.from_user.id if message.from_user else 0
        await message.answer(
            f"❌ Ошибка: {html.escape(str(e))}",
            parse_mode="HTML",
            reply_markup=await keyboard_for_user(uid),
        )


@dp.message(Command("preview"))
async def preview_cmd(message: Message):
    if not is_private(message):
        return
    await send_report_preview(message, demo=False)


@dp.message(Command("preview_demo"))
async def preview_demo_cmd(message: Message):
    if not is_private(message):
        return
    await send_report_preview(message, demo=True)


@dp.message(lambda m: is_private(m) and m.text in {BTN_PREVIEW_REPORT, "👁 Hisobot ko'rish"})
async def preview_btn(message: Message):
    await send_report_preview(message, demo=False)


# ============================================================
# Hub: avtomatik qabul (HTTP + ingest guruh)
# ============================================================


async def _hub_apply_rows(rows: list[dict], *, via: str) -> int:
    n = 0
    for row in rows:
        await record_event(
            tg_id=int(row["tg_id"]),
            day=row["day"],
            bot_key=row["bot_key"],
            summary=row["summary"],
        )
        n += 1
    if n:
        logging.info("Hub ingest %s: %s ta yozuv", via, n)
    return n


@dp.message(Command("hublink"))
async def hublink_cmd(message: Message):
    """Admin: avtomatik ulanish bo'yicha ko'rsatma."""
    if not is_private(message) or not is_admin(message.from_user.id):
        return
    from admin_status import resolve_public_hub_url

    url = resolve_public_hub_url()
    ingest = INGEST_CHAT_ID
    uid = message.from_user.id if message.from_user else 0
    lines = [
        "🔗 <b>Автоматическая связь</b> (forward не обязателен)",
        "",
        "<b>1) Рабочие боты сами отправляют</b> (после завершения):",
        "У каждого бота на Railway:",
    ]
    if url:
        lines.append(f"<code>YORDAMCHI_HUB_URL={url}</code>")
    else:
        lines.append("<code>YORDAMCHI_HUB_URL=https://…railway.app</code>")
    lines.append("<code>YORDAMCHI_HUB_SECRET=…</code> (тот же, что у помощника)")
    lines.append("<code>TZ=Asia/Tashkent</code>")
    lines.extend(
        [
            "",
            "<b>2) Бот-помощник</b>:",
            "<code>YORDAMCHI_HUB_SECRET=…</code>",
            "<code>DB_PATH=/data/data.db</code> + Volume /data",
            "",
            "<b>3) Резерв (Telegram)</b> — если Web/HTTP не работает:",
            "Скрытая группа → <code>YORDAMCHI_INGEST_CHAT_ID</code>",
            "В рабочих ботах: <code>YORDAMCHI_BOT_TOKEN</code> + ID этой группы",
            f"Сейчас ingest-группа: <code>{ingest or 'не задана'}</code>",
            "",
            "Если переслать карточки из группы <b>forward</b>, бот тоже разберёт их.",
            "",
            "Проверка: 📊 Состояние системы · /hubtoday",
            "Живая панель: /live (Web App в группе)",
            "Сессия бота: event_type=session_start|session_end + metadata",
            "Вручную: /forward (только резерв)",
        ]
    )
    await message.answer(
        "\n".join(lines),
        parse_mode="HTML",
        reply_markup=await keyboard_for_user(uid),
    )


@dp.message(
    lambda m: INGEST_CHAT_ID
    and m.chat
    and m.chat.id == INGEST_CHAT_ID
    and (m.text or m.caption)
)
async def hub_chat_auto_ingest(message: Message):
    """
    Ingest guruh: HUB| qatorlari va guruh kartalari (forward_import).
    Ish botlari push qiladi — admin forward qilishi shart emas.
    """
    text = (message.text or message.caption or "").strip()
    if not text:
        return
    try:
        if text.startswith("HUB|"):
            parts = text.split("|", 4)
            if len(parts) < 5 or parts[0] != "HUB":
                return
            day_s, tg_s, bot_key, summary = parts[1], parts[2], parts[3], parts[4]
            await record_event(
                tg_id=int(tg_s),
                day=day_s,
                bot_key=bot_key,
                summary=summary,
            )
            logging.info("Hub telegram HUB| ok: tg=%s bot=%s", tg_s, bot_key)
        else:
            fallback = forward_message_day(message)
            if not fallback and message.date:
                fallback = message.date.date().isoformat()
            items = parse_forward_text(
                text, employees=EMPLOYEES, fallback_day=fallback
            )
            if not items:
                return
            merged = aggregate_hub_events(items)
            await _hub_apply_rows(merged, via="ingest-parse")
        try:
            await message.delete()
        except Exception:
            pass
        try:
            await message.react([{"type": "emoji", "emoji": "👍"}])
        except Exception:
            pass
    except Exception as e:
        logging.warning("Hub chat ingest xato: %s", e)


# ============================================================
# MAIN
# ============================================================

async def _auto_backup_db() -> None:
    try:
        out = os.path.join(os.path.dirname(DB_PATH) or ".", "backups")
        write_backup_files(DB_PATH, out)
        logging.info("Auto backup yozildi: %s", out)
    except Exception:
        logging.exception("Auto backup xato")


async def main():
    from aiogram.exceptions import TelegramConflictError

    from telegram_polling_guard import WebhookLockdownError, ensure_polling_mode, webhook_watchdog

    try:
        await ensure_polling_mode(bot)
        await verify_bot_identity(bot, expected_username=_SECURITY_CFG["expected_username"])
    except WebhookLockdownError:
        logging.critical("Startup aborted: foreign webhook — revoke token in BotFather if hijacked")
        raise
    asyncio.create_task(webhook_watchdog(bot))

    logging.info(persistence_status_line(DB_PATH))
    try:
        from db_backup import write_backup_files

        if os.path.isfile(DB_PATH):
            write_backup_files(DB_PATH, os.path.join(os.path.dirname(DB_PATH) or ".", "backups"))
    except Exception:
        logging.exception("Startup JSON zaxira xato")
    init_cross_bot_schema()
    try:
        from hub_yunus_shuxrat_fix import migrate_yunus_shuxrat_attribution

        yx = await migrate_yunus_shuxrat_attribution(db_exec, db_fetchone)
        if yx.get("moved"):
            logging.info("Yunus/Shuxrat DB tuzatish: %s", yx["moved"])
    except Exception:
        logging.exception("Yunus/Shuxrat migratsiya xato")
    try:
        from cross_bot_hub import migrate_legacy_hub_tg_ids

        n_hub = await migrate_legacy_hub_tg_ids()
        if n_hub:
            logging.info("Hub legacy tg_id: %s qator yangilandi", n_hub)
    except Exception:
        logging.exception("Hub legacy tg_id migratsiya xato")
    maintenance: dict = {}
    try:
        maintenance = await run_startup_maintenance(DB_PATH)
        br = maintenance.get("baseline") or {}
        if br.get("restored"):
            logging.warning("Baseline tiklandi: %s hisobot", br.get("after"))
        if maintenance.get("hub_purge"):
            logging.info("Hub purge: %s yozuv", maintenance["hub_purge"])
        if maintenance.get("hub_restore"):
            logging.info("Hub restore: %s yozuv", maintenance["hub_restore"])
        if maintenance.get("hub_repair"):
            logging.info("Hub repair: %s guruh", maintenance["hub_repair"])
    except Exception:
        logging.exception("Startup maintenance xato")
    try:
        n = await ensure_hub_seed()
        if n:
            logging.info("Boshlang'ich hub: %s yozuv yuklandi", n)
    except Exception:
        logging.exception("Hub seed xato")
    try:
        m = await ensure_metrics_seed(db_fetchone, db_exec, categories=CATEGORIES)
        if m:
            logging.info("Yordamchi seed: %s yozuv kiritildi", m)
    except Exception:
        logging.exception("Metrics seed xato")
    await seed_pins()
    await migrate_legacy_employee_links()
    await migrate_legacy_categories()
    await split_replacement_history()
    for tg_id, emp_name in TG_EMPLOYEE.items():
        await db_exec(
            "INSERT OR REPLACE INTO employee_links(tg_id, employee) VALUES (?, ?)",
            (int(tg_id), emp_name),
        )
    try:
        stats = (maintenance.get("stats") if maintenance else None) or {}
        await bot.send_message(
            REPORT_ADMIN_DM_ID,
            format_startup_admin_message(stats, maintenance or {}),
            parse_mode="HTML",
        )
    except Exception:
        logging.exception("Startup admin xabari yuborilmadi")
    hub_runner = await start_ingest_server()
    dmboard_task = asyncio.create_task(
        start_dmboard_watcher(bot, db_exec, db_fetchone, GROUP_ID),
        name="dmboard-watch",
    )
    try:
        await setup_live_webapp_menus(bot)
    except Exception:
        logging.exception("Live webapp menus xato")
    scheduler = setup_scheduler()
    try:
        await maybe_catchup_ranking()
    except Exception:
        logging.exception("Kunlik reyting catch-up xato")
    try:
        logging.info(
            "Starting polling (single instance). HTTP 409 = token used elsewhere — revoke at BotFather."
        )
        await dp.start_polling(bot, drop_pending_updates=True)
    except TelegramConflictError:
        logging.critical(
            "Telegram 409 Conflict: another getUpdates client holds BOT_TOKEN — stop duplicates or revoke token"
        )
        raise
    finally:
        dmboard_task.cancel()
        if scheduler:
            scheduler.shutdown(wait=False)
        if hub_runner:
            await hub_runner.cleanup()

if __name__ == "__main__":
    asyncio.run(main())
