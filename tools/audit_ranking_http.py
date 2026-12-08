"""Period reyting — faceid + barcha botlar (hub DB yo'q bo'lsa HTTP)."""
from __future__ import annotations

import asyncio
import os
import re
import sys
from collections import defaultdict
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cross_bot_hub import fetch_merged_latest_by_bot
from daily_report_card import BOT_ORDER, score_bot_summary
from ranking_broadcast import period_days_through

PERIOD = "2026-08"
REF = date(2026, 8, 21)
TARGETS = {
    "Samadov To'lqin": {6001619806},
    "Shernazarov Tolib": {5465963344},
}


async def audit():
    days = period_days_through(PERIOD, REF)
    for emp, tg_set in TARGETS.items():
        print(f"\n=== {emp} ===")
        bot_by_key = {k: 0 for k in BOT_ORDER}
        by_day: dict[str, dict[str, int]] = defaultdict(dict)
        work_sec = 0
        for day_iso in days:
            ev = await fetch_merged_latest_by_bot(tg_set, day_iso)
            for key in BOT_ORDER:
                if key not in ev:
                    continue
                sc, ws = score_bot_summary(key, ev[key])
                if sc or ws or (ev[key] or "").strip():
                    bot_by_key[key] += sc
                    work_sec += ws
                    if sc:
                        by_day[day_iso][key] = sc
        total = sum(bot_by_key.values())
        print(f"Bot jami: {total}")
        print(f"Ish vaqti (sec): {work_sec}")
        for k, v in bot_by_key.items():
            if v:
                print(f"  {k}: {v}")
        print("Kunlik (noldan farqli):")
        for day in sorted(by_day):
            print(f"  {day}: {by_day[day]}")


if __name__ == "__main__":
    asyncio.run(audit())
