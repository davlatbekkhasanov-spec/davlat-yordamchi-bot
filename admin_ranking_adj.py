"""Admin: bonus / jarima — guruh + xodim lichkasi (PNG kartochka + ping)."""

from __future__ import annotations

import html
import logging

from aiogram import Bot
from aiogram.types import BufferedInputFile, Message, ReplyKeyboardMarkup, KeyboardButton

from adj_announcement_card import render_adj_card_png
from employee_photos import load_photo_for_employee
from employee_tg_map import resolve_owner_tg_id
from ranking_adjustments import (
    BTN_ADJ_CONFIRM,
    insert_adjustment,
)

log = logging.getLogger(__name__)


def _adj_confirm_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=BTN_ADJ_CONFIRM)],
            [KeyboardButton(text="❌ Отмена")],
        ],
        resize_keyboard=True,
    )


def _start_adj(uid: int, kind: str) -> dict:
    return {
        "admin_rank_adj": {
            "kind": kind,
            "step": "employee",
            "employee": None,
            "points": None,
        }
    }


def _kind_label(kind: str) -> str:
    return "Бонус" if kind == "bonus" else "Жарима"


def _employee_mention(employee: str, tg_id: int | None) -> str:
    safe = html.escape(employee)
    if tg_id:
        return f'<a href="tg://user?id={int(tg_id)}">{safe}</a>'
    return f"<b>{safe}</b>"


def format_short_caption(
    *,
    kind: str,
    employee: str,
    points: int,
    tg_id: int | None,
) -> str:
    """PNG kartochka ostidagi qisqa ping."""
    who = _employee_mention(employee, tg_id)
    if kind == "bonus":
        return f"🏆 {who}\n<b>+{points}</b> бонус · добавлено в рейтинг"
    return f"⛔ {who}\n<b>−{points}</b> штраф · снято с рейтинга"


def format_admin_saved_note(*, kind: str, points: int) -> str:
    if kind == "bonus":
        return f"✅ Сохранено в базу · в рейтинг <b>+{points}</b>"
    return f"✅ Сохранено в базу · из рейтинга <b>−{points}</b>"


async def _send_adj_card(
    bot: Bot,
    chat_id: int,
    caption: str,
    *,
    card_png: bytes | None = None,
) -> bool:
    try:
        if card_png:
            await bot.send_photo(
                chat_id,
                BufferedInputFile(card_png, filename="bonus_jarima.png"),
                caption=caption[:1024],
                parse_mode="HTML",
            )
        else:
            await bot.send_message(chat_id, caption, parse_mode="HTML")
        return True
    except Exception:
        log.exception("Bonus/jarima xabar (chat=%s)", chat_id)
        return False


async def handle_bonus_start(
    message: Message,
    *,
    user_state: dict,
    employees: list[str],
    employees_kb,
    admin_status_kb,
    is_admin,
) -> None:
    if not is_admin(message.from_user.id):
        return
    uid = message.from_user.id
    user_state[uid] = _start_adj(uid, "bonus")
    await message.answer(
        "➕ <b>Бонусные очки</b>\n\nВыберите сотрудника (добавятся в рейтинг):",
        parse_mode="HTML",
        reply_markup=employees_kb(with_all=False),
    )


async def handle_penalty_start(
    message: Message,
    *,
    user_state: dict,
    employees: list[str],
    employees_kb,
    is_admin,
) -> None:
    if not is_admin(message.from_user.id):
        return
    uid = message.from_user.id
    user_state[uid] = _start_adj(uid, "penalty")
    await message.answer(
        "➖ <b>Штрафные очки</b>\n\nВыберите сотрудника (снимутся с рейтинга):",
        parse_mode="HTML",
        reply_markup=employees_kb(with_all=False),
    )


async def handle_employee_pick(
    message: Message,
    *,
    user_state: dict,
    employees: list[str],
    is_admin,
) -> bool:
    if not is_admin(message.from_user.id):
        return False
    uid = message.from_user.id
    st = user_state.get(uid, {}).get("admin_rank_adj")
    if not st or st.get("step") != "employee":
        return False
    text = (message.text or "").strip()
    if text not in employees:
        return False
    st["employee"] = text
    st["step"] = "points"
    kind = st["kind"]
    await message.answer(
        f"👤 {html.escape(text)}\n\n"
        f"Введите <b>число очков</b> для «{_kind_label(kind)}» (например 25):",
        parse_mode="HTML",
        reply_markup=ReplyKeyboardMarkup(
            keyboard=[[KeyboardButton(text="❌ Отмена")]],
            resize_keyboard=True,
        ),
    )
    return True


async def handle_points(
    message: Message,
    *,
    user_state: dict,
    is_admin,
) -> bool:
    if not is_admin(message.from_user.id):
        return False
    uid = message.from_user.id
    st = user_state.get(uid, {}).get("admin_rank_adj")
    if not st or st.get("step") != "points":
        return False
    raw = (message.text or "").strip()
    if not raw.isdigit() or int(raw) <= 0:
        await message.answer("❌ Только положительное число (1, 2, 3 …).")
        return True
    st["points"] = int(raw)
    st["step"] = "confirm"
    emp = st["employee"]
    pts = st["points"]
    kind = st["kind"]
    sign = "+" if kind == "bonus" else "−"
    preview = (
        f"👤 {html.escape(emp or '')}\n"
        f"📌 {_kind_label(kind)}: <b>{sign}{pts}</b> (рейтинг)\n\n"
        "После подтверждения в <b>группу</b> уйдёт PNG-карточка "
        "(сотруднику тоже отправится в личку)."
    )
    await message.answer(
        preview,
        parse_mode="HTML",
        reply_markup=_adj_confirm_kb(),
    )
    return True


async def handle_confirm(
    message: Message,
    *,
    bot: Bot,
    user_state: dict,
    db_execute,
    db_fetchone,
    is_admin,
    get_period_key,
    today_local,
    admin_status_kb,
    group_id: int = 0,
    adj_to_group: bool = True,
) -> bool:
    if not is_admin(message.from_user.id):
        return False
    uid = message.from_user.id
    root = user_state.get(uid, {})
    st = root.get("admin_rank_adj")
    if not st or st.get("step") != "confirm":
        return False

    emp = st.get("employee")
    pts = st.get("points")
    kind = st.get("kind")
    if not emp or not pts or kind not in ("bonus", "penalty"):
        await message.answer("❌ Данные неполные. Начните заново.")
        user_state.pop(uid, None)
        return True

    today = today_local()
    period = get_period_key(today)
    day_iso = today.isoformat()

    await insert_adjustment(
        db_execute,
        period=period,
        day_iso=day_iso,
        employee=emp,
        kind=kind,
        points=pts,
        admin_tg_id=uid,
    )

    emp_tg = resolve_owner_tg_id(emp)
    avatar = await load_photo_for_employee(
        db_fetchone,
        tg_id=emp_tg,
        employee=emp,
    )
    try:
        card_png = await render_adj_card_png(
            kind=kind,
            employee=emp,
            points=pts,
            period=period,
            day_iso=day_iso,
            avatar=avatar,
        )
    except Exception:
        log.exception("Kartochka PNG yaratish xato")
        card_png = b""

    if not card_png or len(card_png) < 500:
        await message.answer(
            "❌ Карточка не создана. Повторите попытку или свяжитесь с администратором.",
            reply_markup=admin_status_kb(),
        )
        user_state.pop(uid, None)
        return True

    caption = format_short_caption(
        kind=kind,
        employee=emp,
        points=pts,
        tg_id=emp_tg,
    )

    group_ok = False
    if adj_to_group and group_id:
        group_ok = await _send_adj_card(bot, int(group_id), caption, card_png=card_png)

    emp_notified = False
    if emp_tg and int(emp_tg) != int(uid):
        emp_notified = await _send_adj_card(
            bot, int(emp_tg), caption, card_png=card_png
        )

    tail_parts: list[str] = []
    if adj_to_group and group_id:
        if group_ok:
            tail_parts.append(f"<i>Отправлено в группу</i> (<code>{group_id}</code>).")
        else:
            tail_parts.append(
                "⚠️ <i>Не отправилось в группу — проверьте права бота-админа и письма в группе.</i>"
            )
    if emp_tg and int(emp_tg) != int(uid):
        if emp_notified:
            tail_parts.append("<i>Карточка также отправлена сотруднику.</i>")
        else:
            tail_parts.append(
                "⚠️ <i>В личку сотруднику не ушло — нужно нажать /start у бота.</i>"
            )
    elif emp_tg:
        tail_parts.append("<i>(Сотрудник — это ваш профиль.)</i>")
    elif not (adj_to_group and group_id and group_ok):
        tail_parts.append("<i>Telegram ID не найден.</i>")
    if not avatar:
        tail_parts.append("<i>📷 Фото сотрудника сделает карточку нагляднее.</i>")

    tail = "\n\n" + "\n".join(tail_parts) if tail_parts else ""
    await message.answer(
        format_admin_saved_note(kind=kind, points=pts) + tail,
        parse_mode="HTML",
        reply_markup=admin_status_kb(),
    )

    user_state.pop(uid, None)
    return True


async def handle_cancel(
    message: Message,
    *,
    user_state: dict,
    is_admin,
    admin_status_kb,
) -> bool:
    if not is_admin(message.from_user.id):
        return False
    uid = message.from_user.id
    if "admin_rank_adj" not in user_state.get(uid, {}):
        return False
    user_state.pop(uid, None)
    await message.answer("Отменено.", reply_markup=admin_status_kb())
    return True
