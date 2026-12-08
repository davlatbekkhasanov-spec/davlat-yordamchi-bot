"""Restore corrupted hub SQLite from startup backups, then seed bundled photos."""

from __future__ import annotations

import os
import shutil
import sqlite3
import sys
from glob import glob
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from employee_photos import init_schema, seed_bundled_employee_photos  # noqa: E402
from persist_data import resolve_db_path  # noqa: E402


def _db_ok(path: str) -> bool:
    if not os.path.isfile(path) or os.path.getsize(path) < 512:
        return False
    try:
        conn = sqlite3.connect(path)
        conn.execute("PRAGMA quick_check").fetchone()
        conn.execute("PRAGMA journal_mode=WAL")
        conn.close()
        return True
    except sqlite3.Error:
        return False


def _latest_startup_backup(db_path: str) -> str | None:
    backup_dir = os.path.join(os.path.dirname(os.path.abspath(db_path)), "backups")
    files = sorted(glob(os.path.join(backup_dir, "startup_*.db")), reverse=True)
    for candidate in files:
        if _db_ok(candidate):
            return candidate
    return None


def main() -> int:
    db_path = resolve_db_path()
    print("db_path", db_path, flush=True)
    if not _db_ok(db_path):
        src = _latest_startup_backup(db_path)
        if not src:
            print("ERROR: database corrupt and no valid startup_*.db backup", flush=True)
            return 1
        corrupt = db_path + ".corrupt"
        if os.path.isfile(db_path):
            shutil.move(db_path, corrupt)
            print("moved corrupt db to", corrupt, flush=True)
        shutil.copy2(src, db_path)
        print("restored from", src, flush=True)
        if not _db_ok(db_path):
            print("ERROR: restored backup still invalid", flush=True)
            return 1

    conn = sqlite3.connect(db_path)
    init_schema(conn)
    n = seed_bundled_employee_photos(conn)
    conn.commit()
    conn.close()
    print("seeded_bundled", n, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())