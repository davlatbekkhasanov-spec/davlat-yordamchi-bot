"""Period reyting minus manbasi — bir martalik audit."""
from __future__ import annotations

import os
import sqlite3
from collections import defaultdict
from datetime import date, timedelta

DB = os.getenv("DB_PATH", "/data/data.db")
PERIOD = "2026-08"
REF = date(2026, 8, 21)
TARGETS = {
    6001619806: "Samadov To'lqin",
    5465963344: "Shernazarov Tolib",
}

BOT_ORDER = (
    "omborga", "ombor", "yuk", "sklad", "mesta", "inventarizatsiya",
    "navbatchi", "ishxona", "faceid",
)


def period_days(period: str, ref: date) -> list[str]:
    y, m = map(int, period.split("-"))
    start = date(y, m, 2)
    out = []
    d = start
    while d <= ref:
        out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def score_faceid(summary: str) -> int:
    import re
    m = re.search(r"ball\s*[=:]?\s*([+-]?\d+)", (summary or "").lower())
    return int(m.group(1)) if m else 0


def score_ishxona(summary: str) -> int:
    import re
    sl = (summary or "").lower()
    m = re.search(r"ochiq\s*=\s*(\d+)", sl)
    if m:
        return -40 * int(m.group(1))
    if "shikoyat" in sl:
        return -40
    return 0


def score_navbatchi(summary: str) -> int:
    import re
    m = re.search(r"ball\s*[=:]?\s*([+-]?\d+)", (summary or "").lower())
    return int(m.group(1)) if m else 0


def score_simple(key: str, summary: str) -> int:
    if key == "faceid":
        return score_faceid(summary)
    if key == "ishxona":
        return score_ishxona(summary)
    if key == "navbatchi":
        return score_navbatchi(summary)
    return 0


def main() -> None:
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    days = period_days(PERIOD, REF)

    for tg, name in TARGETS.items():
        print(f"\n=== {name} (tg={tg}) ===")

        cat = conn.execute(
            """
            SELECT COALESCE(SUM(value),0) FROM reports
            WHERE period=? AND employee IN (?, ?, ?)
            """,
            (PERIOD, name, name.replace("To'lqin", "Tulqin"), name),
        ).fetchone()[0]
        print(f"Kategoriya (reports): {cat}")

        bot_totals: dict[str, int] = defaultdict(int)
        by_day: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        events = conn.execute(
            """
            SELECT day, bot_key, summary FROM cross_bot_events
            WHERE tg_id=? AND day>=? AND day<=?
            ORDER BY day, bot_key
            """,
            (tg, days[0], days[-1]),
        ).fetchall()

        for r in events:
            key = r["bot_key"]
            if key not in BOT_ORDER:
                continue
            if key in ("faceid", "ishxona", "navbatchi"):
                sc = score_simple(key, r["summary"])
            else:
                sc = 0  # skip positive bot parse for brevity
            if sc != 0:
                bot_totals[key] += sc
                by_day[r["day"]][key] += sc

        neg_bots = {k: v for k, v in bot_totals.items() if v < 0}
        print(f"Bot minuslar: {dict(neg_bots) or '—'}")
        print(f"Bot jami (faqat manfiy botlar): {sum(neg_bots.values())}")

        adj = conn.execute(
            """
            SELECT day, kind, points FROM ranking_adjustments
            WHERE period=? AND employee=?
            """,
            (PERIOD, name),
        ).fetchall()
        if adj:
            print("Adjustments:", [dict(x) for x in adj])
        else:
            print("Adjustments: —")

        print("Kunlik minus (faceid/ishxona/navbatchi):")
        for day in sorted(by_day):
            parts = by_day[day]
            if any(v < 0 for v in parts.values()):
                print(f"  {day}: {dict(parts)}")

        # Face ID events detail
        fi = [r for r in events if r["bot_key"] == "faceid"]
        if fi:
            print(f"Face ID yozuvlar ({len(fi)}):")
            for r in fi:
                print(f"  {r['day']}: {r['summary'][:120]}")

        print(f"Taxminiy jami: kategoriya {cat} + bot {sum(bot_totals.values())}")


if __name__ == "__main__":
    main()
