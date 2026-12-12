#!/usr/bin/env python3
"""SQLite repair: backup API + REINDEX + integrity_check."""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path


def repair(src: str, dst: str) -> tuple[str, bool]:
    src_p = Path(src)
    if not src_p.is_file():
        raise SystemExit(f"missing: {src}")
    Path(dst).unlink(missing_ok=True)
    s = sqlite3.connect(str(src_p))
    d = sqlite3.connect(dst)
    try:
        s.backup(d)
        d.commit()
    finally:
        s.close()
    d.close()

    c = sqlite3.connect(dst)
    try:
        ic = c.execute("PRAGMA integrity_check").fetchone()[0]
        if ic != "ok":
            try:
                c.execute("REINDEX")
                c.commit()
                ic = c.execute("PRAGMA integrity_check").fetchone()[0]
            except sqlite3.DatabaseError:
                pass
        if ic != "ok":
            # ranking_broadcasts index — qayta yaratish
            try:
                c.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS _rb_bak AS SELECT * FROM ranking_broadcasts;
                    DROP TABLE ranking_broadcasts;
                    CREATE TABLE ranking_broadcasts (
                        day TEXT PRIMARY KEY,
                        sent_at TEXT NOT NULL
                    );
                    INSERT OR IGNORE INTO ranking_broadcasts SELECT * FROM _rb_bak;
                    DROP TABLE IF EXISTS _rb_bak;
                    """
                )
                c.commit()
                ic = c.execute("PRAGMA integrity_check").fetchone()[0]
            except sqlite3.Error as e:
                return str(e), False
        return ic, ic == "ok"
    finally:
        c.close()


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("src")
    p.add_argument("dst", nargs="?", default="")
    args = p.parse_args()
    dst = args.dst or str(Path(args.src).with_suffix(".repaired.db"))
    ic, ok = repair(args.src, dst)
    print(f"dst={dst}")
    print(f"integrity_check={ic}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())