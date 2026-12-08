"""Admin: bitta tugmada kanallar va integratsiya holati."""

from __future__ import annotations

import asyncio
import json
import os
import urllib.error
import urllib.request

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import KeyboardButton, Message, ReplyKeyboardMarkup, ReplyKeyboardRemove

from cross_bot_hub import BOT_LABELS, count_employee_links, hub_stats_today
from ranking_adjustments import BTN_BONUS, BTN_PENALTY
from yordamchi_push import today_iso

BTN_ADMIN_STATUS = "📊 Состояние системы"
BTN_PREVIEW_REPORT = "👁 Просмотр отчёта"
BTN_ADMIN_EMP_REPORT = "👥 Отчёт сотрудника"
BTN_ADMIN_PHOTO = "📷 Фото сотрудника"
BTN_RANKING = "🏆 Рейтинг"
BTN_ANALYTICS = "📈 Анализ Kaizen"


def admin_status_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_ADMIN_STATUS), KeyboardButton(text=BTN_PREVIEW_REPORT)],
            [KeyboardButton(text=BTN_ADMIN_EMP_REPORT), KeyboardButton(text=BTN_ADMIN_PHOTO)],
            [KeyboardButton(text=BTN_RANKING), KeyboardButton(text=BTN_ANALYTICS)],
            [KeyboardButton(text=BTN_BONUS), KeyboardButton(text=BTN_PENALTY)],
        ],
        resize_keyboard=True,
    )


def analytics_dashboard_url() -> str:
    """Admin uchun maxfiy analytics havola."""
    base = resolve_public_hub_url()
    if not base:
        return ""
    secret = (
        os.getenv("ANALYTICS_SECRET", "").strip()
        or os.getenv("YORDAMCHI_HUB_SECRET", "").strip()
    )
    if not secret:
        return ""
    return f"{base}/analytics?token={secret}"


def live_dashboard_url() -> str:
    """Guruh Web App — jonli holat paneli."""
    base = resolve_public_hub_url()
    if not base:
        return ""
    token = os.getenv("LIVE_DASHBOARD_TOKEN", "").strip()
    if token:
        return f"{base}/live?token={token}"
    return f"{base}/live"


def _flag(ok: bool) -> str:
    return "✅" if ok else "❌"


def resolve_public_hub_url() -> str:
    """Boshqa botlar va /health uchun ochiq URL."""
    explicit = os.getenv("YORDAMCHI_HUB_URL", "").strip().rstrip("/")
    if explicit:
        return explicit
    domain = os.getenv("RAILWAY_PUBLIC_DOMAIN", "").strip()
    if domain:
        if domain.startswith("http"):
            return domain.rstrip("/")
        return f"https://{domain}"
    static = os.getenv("RAILWAY_STATIC_URL", "").strip().rstrip("/")
    if static:
        return static
    return ""


def _http_health(url: str) -> tuple[bool, str]:
    base = (url or "").strip().rstrip("/")
    if not base:
        return False, "URL не определён"
    health_url = f"{base}/health"
    req = urllib.request.Request(health_url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            if 200 <= resp.status < 300:
                try:
                    data = json.loads(resp.read().decode("utf-8"))
                    if data.get("ok"):
                        return True, "HTTP /health OK"
                except Exception:
                    return True, f"HTTP {resp.status}"
            return False, f"HTTP {resp.status}"
    except urllib.error.HTTPError as e:
        return False, f"HTTP {e.code}"
    except Exception as e:
        return False, str(e)[:80]


async def _chat_ok(bot: Bot, chat_id: int) -> tuple[bool, str]:
    if not chat_id:
        return False, "не задано"
    try:
        chat = await bot.get_chat(chat_id)
        title = chat.title or chat.username or chat.first_name or str(chat_id)
        return True, title[:60]
    except TelegramAPIError as e:
        return False, str(e)[:80]


async def build_admin_status_report(bot: Bot, admin_uid: int) -> str:
    day = today_iso()
    lines: list[str] = [
        "📊 <b>Состояние системы</b>",
        f"📅 День: {day}",
        f"👤 Ваш ID: <code>{admin_uid}</code>",
        "",
    ]

    group_id = int(os.getenv("GROUP_ID", "0") or "0")
    ingest_id = int(os.getenv("YORDAMCHI_INGEST_CHAT_ID", "0") or "0")
    g_ok, g_info = await _chat_ok(bot, group_id)
    i_ok, i_info = await _chat_ok(bot, ingest_id) if ingest_id else (True, "HTTP-режим — не обязателен")

    lines.append("📢 <b>Каналы</b>")
    rank_grp = os.getenv("RANKING_TO_GROUP", "false").strip().lower() in ("1", "true", "yes", "on")
    adj_grp = os.getenv("ADJ_TO_GROUP", "true").strip().lower() in ("1", "true", "yes", "on")
    lines.append(f"  {_flag(g_ok)} Группа (отчёт / рейтинг / бонус): <code>{group_id}</code>")
    lines.append(f"     Рейтинг → группа: {_flag(rank_grp)} · Бонус/штраф → группа: {_flag(adj_grp)}")
    if g_ok:
        lines.append(f"     → {g_info}")
    else:
        lines.append(f"     ⚠️ {g_info}")

    lines.append(f"  {_flag(i_ok)} Ingest chat: <code>{ingest_id or '—'}</code>")
    if ingest_id:
        lines.append(f"     → {i_info}")
    lines.append("")

    secret_ok = bool(os.getenv("YORDAMCHI_HUB_SECRET", "").strip())
    public_url = resolve_public_hub_url()
    port = os.getenv("PORT", "8080").strip() or "8080"

    local_ok, local_info = await asyncio.to_thread(_http_health, f"http://127.0.0.1:{port}")
    pub_ok, pub_info = (False, "нет открытого домена")
    if public_url:
        pub_ok, pub_info = await asyncio.to_thread(_http_health, public_url)

    hub_receive_ok = secret_ok and (local_ok or pub_ok)
    tg_fb = bool(os.getenv("YORDAMCHI_BOT_TOKEN", "").strip()) and bool(ingest_id)

    lines.append("🔗 <b>Hub (этот бот — центр)</b>")
    lines.append(f"  {_flag(secret_ok)} YORDAMCHI_HUB_SECRET (приём)")
    lines.append(f"  {_flag(local_ok)} Внутренний сервер :{port} — {local_info}")
    if public_url:
        lines.append(f"  {_flag(pub_ok)} Внешний URL — {pub_info}")
        lines.append(f"     <code>{public_url}</code>")
    else:
        lines.append("  ❌ Нет открытого URL (Railway → Networking → Generate domain)")
    lines.append(f"  {_flag(hub_receive_ok)} Hub принимает (HTTP ingest)")
    if tg_fb:
        lines.append("  ✅ Telegram ingest (резерв) тоже включён")
    lines.append("")

    lines.append("📋 <b>Для остальных 5 рабочих ботов</b> (Railway Variables):")
    if public_url and secret_ok:
        lines.append(f"  <code>YORDAMCHI_HUB_URL={public_url}</code>")
        lines.append("  <code>YORDAMCHI_HUB_SECRET=…</code> (тот же, что у помощника)")
        lines.append("  <code>TZ=Asia/Tashkent</code>")
    else:
        lines.append("  Сначала в помощнике нужны SECRET и открытый домен")
    lines.append("")

    links = await count_employee_links()
    stats = await hub_stats_today(day)
    total_events = sum(c for c, _ in stats.values())
    db_path = os.getenv("DB_PATH", "/data/data.db").strip() or "/data/data.db"

    lines.append("💾 <b>Данные</b>")
    lines.append(f"  🗄 Путь БД: <code>{db_path}</code>")
    lines.append(f"  ✅ Привязанных сотрудников: {links}")
    lines.append(f"  📥 События hub сегодня: {total_events}")
    lines.append("")

    lines.append("🤖 <b>Боты (сегодня)</b>")
    order = ("omborga", "ombor", "yuk", "sklad", "mesta", "inventarizatsiya", "navbatchi", "ishxona")
    problems: list[str] = []
    for key in order:
        label = BOT_LABELS.get(key, key)
        cnt, last_at = stats.get(key, (0, None))
        if cnt > 0:
            tail = f", последнее: {last_at}" if last_at else ""
            lines.append(f"  ✅ {label}: {cnt}{tail}")
        else:
            lines.append(f"  ⚪ {label}: нет события")

    unknown = [(k, v) for k, v in stats.items() if k not in order]
    if unknown:
        lines.append("  ℹ️ Неизвестные bot_key:")
        for k, (cnt, last_at) in unknown[:5]:
            tail = f", последнее: {last_at}" if last_at else ""
            lines.append(f"    • {k}: {cnt}{tail}")

    lines.append("")
    if not secret_ok:
        problems.append("Нет YORDAMCHI_HUB_SECRET — ingest выключен")
    if not public_url:
        problems.append("Нет открытого домена — рабочие боты не знают URL")
    elif not pub_ok and not local_ok:
        problems.append("HTTP /health не отвечает — проверьте Web-сервис и PORT")
    if not g_ok:
        problems.append("Не получается писать в группу")
    try:
        from persist_data import has_railway_volume, persistence_status_line

        lines.append(f"  {persistence_status_line(db_path)}")
        if not has_railway_volume():
            problems.append(
                "Railway Volume не подключён — Service → Volumes → mount /data (при деплое БД пропадёт!)"
            )
    except Exception:
        if not db_path.startswith("/data/"):
            problems.append("DB_PATH не в /data — при деплое данные могут пропасть")
    if total_events == 0 and hub_receive_ok:
        problems.append(
            "Сегодня 0 событий — URL+SECRET заданы в рабочих ботах? (обновится после завершения)"
        )

    if problems:
        lines.append("⚠️ <b>Внимание</b>")
        for p in problems[:7]:
            lines.append(f"  • {p}")
    else:
        lines.append("✅ <b>Всё выглядит нормально.</b>")

    return "\n".join(lines)


async def handle_admin_status(
    message: Message,
    bot: Bot,
    *,
    reply_markup: ReplyKeyboardMarkup | ReplyKeyboardRemove | None = None,
) -> None:
    uid = message.from_user.id if message.from_user else 0
    text = await build_admin_status_report(bot, uid)
    kwargs: dict = {"parse_mode": "HTML"}
    if reply_markup is not None:
        kwargs["reply_markup"] = reply_markup
    await message.answer(text, **kwargs)
