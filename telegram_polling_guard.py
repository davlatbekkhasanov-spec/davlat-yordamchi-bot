"""BOT-MARKET / bot-konstruktor webhookini o'chirish — barcha botlar uchun."""
from __future__ import annotations

import asyncio
import logging

log = logging.getLogger(__name__)


async def ensure_polling_mode(bot, *, drop_pending: bool = True) -> None:
    """Webhook bo'lsa o'chiradi — faqat polling ishlashi uchun."""
    me = await bot.get_me()
    wh = await bot.get_webhook_info()
    log.info("Telegram bot: @%s (id=%s)", me.username, me.id)
    if wh.url:
        log.warning(
            "Webhook topildi (%s) — o'chirilmoqda (BOT-MARKET/konstruktor)",
            wh.url,
        )
    # Har doim delete — ba'zan url bo'sh ko'rinsa ham conflict qoladi
    await bot.delete_webhook(drop_pending_updates=drop_pending)
    wh2 = await bot.get_webhook_info()
    if wh2.url:
        log.warning("Webhook hali bor — qayta o'chirilmoqda: %s", wh2.url)
        await bot.delete_webhook(drop_pending_updates=True)
    else:
        log.info("Webhook yo'q — polling rejimi")


async def _webhook_guard_loop(bot, interval_sec: float = 45.0) -> None:
    """Tashqi konstruktor webhook qaytarsa — avtomatik o'chirish."""
    while True:
        await asyncio.sleep(interval_sec)
        try:
            wh = await bot.get_webhook_info()
            if not wh.url:
                continue
            log.warning("Webhook qayta paydo bo'ldi (%s) — o'chirilmoqda", wh.url)
            await bot.delete_webhook(drop_pending_updates=True)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.warning("Webhook guard: %s", e)


def start_webhook_guard(bot, *, interval_sec: float = 45.0) -> asyncio.Task:
    return asyncio.create_task(_webhook_guard_loop(bot, interval_sec=interval_sec))
