"""BOT-MARKET / bot-konstruktor hijack prevention — polling-only lockdown."""
from __future__ import annotations

import asyncio
import logging

log = logging.getLogger(__name__)

WEBHOOK_WATCH_INTERVAL_SEC = 300


class WebhookLockdownError(RuntimeError):
    """Foreign webhook could not be cleared — do not start polling."""


async def ensure_polling_mode(bot, *, drop_pending: bool = True) -> None:
    """Clear webhook and assert empty URL. Raises WebhookLockdownError on boot failure."""
    me = await bot.get_me()
    wh = await bot.get_webhook_info()
    foreign = (wh.url or "").strip()
    log.info(
        "Telegram bot: @%s (id=%s) webhook=%s pending=%s",
        me.username,
        me.id,
        foreign or "(yoq)",
        wh.pending_update_count,
    )
    if foreign:
        log.critical(
            "FOREIGN WEBHOOK on @%s: %s — deleting (BOT-MARKET/konstruktor hijack)",
            me.username,
            foreign,
        )
    await bot.delete_webhook(drop_pending_updates=drop_pending)
    wh2 = await bot.get_webhook_info()
    after = (wh2.url or "").strip()
    log.info("Webhook after delete: url=%s pending=%s", after or "(yoq)", wh2.pending_update_count)
    if after:
        log.critical("WEBHOOK STILL SET after delete_webhook: %s — refusing polling start", after)
        raise WebhookLockdownError(f"webhook not cleared: {after}")
    if foreign:
        log.warning("Foreign webhook removed — polling-only mode restored")
    else:
        log.info("Webhook yo'q — polling rejimi")


async def webhook_watchdog(bot, *, interval_sec: int = WEBHOOK_WATCH_INTERVAL_SEC) -> None:
    """If BOT-MARKET re-attaches a webhook, clear it and log CRITICAL."""
    while True:
        await asyncio.sleep(interval_sec)
        try:
            wh = await bot.get_webhook_info()
            if (wh.url or "").strip():
                log.critical(
                    "WEBHOOK REAPPEARED at runtime: %s — auto-clearing (BOT-MARKET?)",
                    wh.url,
                )
                await ensure_polling_mode(bot, drop_pending=False)
        except WebhookLockdownError:
            log.critical("webhook_watchdog: could not clear webhook — manual revoke/token check")
        except Exception:
            log.exception("webhook_watchdog xato")


def start_webhook_guard(bot, *, interval_sec: float = 45.0) -> asyncio.Task:
    """Backward-compatible alias (prefer webhook_watchdog)."""
    return asyncio.create_task(webhook_watchdog(bot, interval_sec=int(interval_sec)))