"""Private-chat gate helpers, spam slash filtering, startup bot identity verification."""
from __future__ import annotations

import logging
import os
import re
from typing import Any, Awaitable, Callable, Dict, Optional, Set

from aiogram import BaseMiddleware, Bot
from aiogram.enums import ChatType
from aiogram.types import CallbackQuery, Message, TelegramObject

log = logging.getLogger(__name__)

SPAM_CMD_RE = re.compile(
    r"(casino|казино|bet|slot|promo|вирус|earning|mining|crypto|@|http|t\.me/)",
    re.IGNORECASE,
)

KNOWN_PRIVATE_COMMANDS: frozenset[str] = frozenset(
    {
        "start",
        "link",
        "cancel",
        "me",
        "undo",
        "status",
        "delete",
        "del",
        "report",
        "top",
        "ranking",
        "leaders",
        "stats",
        "import",
        "importpaste",
        "kirit",
        "forward",
        "reset_today",
        "reset_yesterday",
        "reset_period",
        "reset_all",
        "setplan",
        "status_system",
        "tizim",
        "analytics",
        "kaizen",
        "live",
        "jonli",
        "pinlive",
        "livemenu",
        "botdebug",
        "syncdata",
        "repairhub",
        "backup",
        "hubtoday",
        "synccategories",
        "preview",
        "preview_demo",
        "hublink",
    }
)

KNOWN_GROUP_COMMANDS: frozenset[str] = frozenset({"live", "jonli"})


def _parse_id_list(raw: str) -> frozenset[int]:
    ids: set[int] = set()
    for part in (raw or "").replace(";", ",").split(","):
        part = part.strip()
        if part.isdigit():
            ids.add(int(part))
    return frozenset(ids)


def load_security_config() -> dict[str, Any]:
    raw = os.getenv("ADMIN_IDS", "").strip()
    admin_ids = _parse_id_list(raw)
    if not admin_ids:
        raise ValueError("ADMIN_IDS topilmadi. Railway env ga kiriting.")
    allowed_raw = os.getenv("ALLOWED_ADMIN_IDS", "").strip()
    allowed = _parse_id_list(allowed_raw) if allowed_raw else frozenset()
    if allowed:
        stray = admin_ids - allowed
        if stray:
            raise ValueError(
                f"ADMIN_IDS ichida ALLOWED_ADMIN_IDS da yo'q IDlar: {','.join(map(str, sorted(stray)))}"
            )
    expected_username = os.getenv("EXPECTED_BOT_USERNAME", "").strip().lstrip("@").lower()
    return {
        "admin_ids": admin_ids,
        "allowed_admin_ids": allowed,
        "expected_username": expected_username,
    }


def make_is_admin(cfg: dict[str, Any]):
    admins: frozenset[int] = cfg["admin_ids"]
    allowed: frozenset[int] = cfg["allowed_admin_ids"]

    def is_admin_user(user_id: int) -> bool:
        if user_id not in admins:
            return False
        if allowed and user_id not in allowed:
            return False
        return True

    return is_admin_user


async def verify_bot_identity(bot: Bot, *, expected_username: str) -> None:
    """Read-only check: getMe + getMyShortDescription (no profile writes)."""
    if not expected_username:
        log.info("EXPECTED_BOT_USERNAME unset — skip identity check")
        return
    me = await bot.get_me()
    short_desc = ""
    try:
        short_desc = (await bot.get_my_short_description()).short_description or ""
    except Exception:
        log.exception("getMyShortDescription failed")
    uname = (me.username or "").lower()
    expected = expected_username.lower()
    if uname != expected:
        log.critical(
            "BOT IDENTITY MISMATCH: getMe @%s != EXPECTED_BOT_USERNAME @%s (id=%s)",
            me.username,
            expected,
            me.id,
        )
        raise RuntimeError(f"wrong bot username: @{me.username}, expected @{expected}")
    log.info(
        "Bot identity OK: @%s id=%s first_name=%r short_description_len=%s",
        me.username,
        me.id,
        me.first_name,
        len(short_desc),
    )


class SpamSlashMiddleware(BaseMiddleware):
    """Drop unknown /commands that look like spam (non-admins only)."""

    def __init__(self, is_admin_user) -> None:
        self._is_admin = is_admin_user
        super().__init__()

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        if not isinstance(event, Message) or not event.text:
            return await handler(event, data)
        text = event.text.strip()
        if not text.startswith("/"):
            return await handler(event, data)
        uid = event.from_user.id if event.from_user else 0
        if self._is_admin(uid):
            return await handler(event, data)
        cmd = text.split()[0].split("@")[0][1:].lower()
        payload = text.split(maxsplit=1)[1] if " " in text else ""
        if cmd == "start" and payload and ("@" in payload or SPAM_CMD_RE.search(payload)):
            log.warning("Dropped spam /start payload uid=%s", uid)
            return None
        if event.chat.type == ChatType.PRIVATE and cmd in KNOWN_PRIVATE_COMMANDS:
            return await handler(event, data)
        if event.chat.type != ChatType.PRIVATE and cmd in KNOWN_GROUP_COMMANDS:
            return await handler(event, data)
        if SPAM_CMD_RE.search(cmd) or SPAM_CMD_RE.search(text):
            log.warning("Dropped spam slash command uid=%s cmd=%r", uid, cmd)
            return None
        if event.chat.type == ChatType.PRIVATE and cmd not in KNOWN_PRIVATE_COMMANDS:
            log.warning("Dropped unknown slash command uid=%s cmd=%r", uid, cmd)
            return None
        return await handler(event, data)


class PrivateCallbackMiddleware(BaseMiddleware):
    def __init__(self, is_admin_user, has_employee_access) -> None:
        self._is_admin = is_admin_user
        self._has_employee_access = has_employee_access
        super().__init__()

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        if not isinstance(event, CallbackQuery):
            return await handler(event, data)
        uid = event.from_user.id if event.from_user else 0
        if self._is_admin(uid) or self._has_employee_access(uid):
            return await handler(event, data)
        log.warning("Blocked callback from unregistered uid=%s data=%r", uid, event.data)
        try:
            await event.answer()
        except Exception:
            pass
        return None