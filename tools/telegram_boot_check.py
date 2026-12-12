import asyncio
import os
import sys
from aiogram import Bot

async def main():
    t = os.getenv("BOT_TOKEN", "").strip()
    if not t:
        print("BOT_TOKEN missing"); sys.exit(1)
    b = Bot(token=t)
    try:
        await b.delete_webhook(drop_pending_updates=True)
        wh = await b.get_webhook_info()
        me = await b.get_me()
        print(f"getMe: @{me.username} id={me.id} webhook={wh.url or '(empty)'}")
    finally:
        await b.session.close()

asyncio.run(main())