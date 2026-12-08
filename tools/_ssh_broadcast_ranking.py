import asyncio
import sys

from datetime import datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Tashkent")


async def main() -> None:
    day = (sys.argv[1] if len(sys.argv) > 1 else "").strip()
    if not day:
        day = datetime.now(TZ).date().isoformat()
    import bot as hub

    ok = await hub.broadcast_daily_ranking(day_iso=day, force=True)
    print("broadcast", day, ok)


asyncio.run(main())