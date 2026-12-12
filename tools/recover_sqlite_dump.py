#!/usr/bin/env python3
"""iterdump -> yangi DB (buzilgan indekslardan qochish)."""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path


def recover(src: str, dst: str) -> str:
    Path(dst).unlink(missing_ok=True)
    s = sqlite3.connect(src)
    d = sqlite3.connect(dst)
    try:
        for line in s.iterdump():
            if line.startswith("CREATE INDEX") or line.startswith("CREATE UNIQUE INDEX"):
                continue
            try:
                d.executescript(line)
            except sqlite3.Error:
                pass
        d.commit()
    finally:
        s.close()
        d.close()
    c = sqlite3.connect(dst)
    ic = c.execute("PRAGMA integrity_check").fetchone()[0]
    c.close()
    return ic


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("src")
    p.add_argument("dst")
    args = p.parse_args()
    ic = recover(args.src, args.dst)
    print("integrity:", ic)
    return 0 if ic == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())