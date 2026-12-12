"""Deploydan keyin SQLite yo'qolmasin — volume, migratsiya, startup zaxira."""

from __future__ import annotations

import logging
import os
import shutil
from datetime import datetime
from zoneinfo import ZoneInfo

log = logging.getLogger(__name__)
TZ = ZoneInfo(os.getenv("TZ", "Asia/Tashkent"))

DEFAULT_DATA_DIR = "/data"
_STARTUP_BACKUP_KEEP = max(5, int(os.getenv("STARTUP_BACKUP_KEEP", "30")))


def resolve_db_path(*, env_key: str = "DB_PATH", default_filename: str = "data.db") -> str:
    """DB yo'li: env > Railway volume > /data."""
    raw = (os.getenv(env_key, "") or "").strip()
    if raw:
        return raw
    mount = (os.getenv("RAILWAY_VOLUME_MOUNT_PATH", "") or "").strip()
    if mount:
        return os.path.join(mount, default_filename)
    return os.path.join(DEFAULT_DATA_DIR, default_filename)


def ensure_data_dir(db_path: str) -> str:
    directory = os.path.dirname(os.path.abspath(db_path)) or "."
    os.makedirs(directory, exist_ok=True)
    return directory


def has_railway_volume() -> bool:
    return bool((os.getenv("RAILWAY_VOLUME_MOUNT_PATH", "") or "").strip())


def migrate_legacy_db(target_path: str, *extra_legacy: str) -> str | None:
    """Bo'sh/yangi DB bo'lsa — eski fayllardan nusxa (bir martalik)."""
    target = os.path.abspath(target_path)
    if os.path.isfile(target) and os.path.getsize(target) > 512:
        return None

    base = os.path.basename(target)
    candidates: list[str] = []
    for p in (*extra_legacy, base, "data.db", os.path.join("/app", base), os.path.join("/app", "data.db")):
        if p and p not in candidates:
            candidates.append(p)

    for src in candidates:
        src_abs = src if os.path.isabs(src) else os.path.abspath(src)
        if src_abs == target or not os.path.isfile(src_abs):
            continue
        try:
            if os.path.getsize(src_abs) < 1:
                continue
            ensure_data_dir(target)
            shutil.copy2(src_abs, target)
            log.warning("DB migratsiya: %s -> %s", src_abs, target)
            return src_abs
        except OSError as exc:
            log.warning("DB migratsiya xato %s: %s", src_abs, exc)
    return None


def _prune_backups(directory: str, prefix: str, keep: int) -> None:
    try:
        names = sorted(
            (n for n in os.listdir(directory) if n.startswith(prefix) and n.endswith(".db")),
            reverse=True,
        )
    except OSError:
        return
    for old in names[keep:]:
        try:
            os.remove(os.path.join(directory, old))
        except OSError:
            pass


def startup_sqlite_backup(db_path: str, backup_dir: str | None = None) -> str | None:
    """Har ishga tushishda DB nusxasi (/data/backups)."""
    if not os.path.isfile(db_path):
        return None
    out = backup_dir or os.path.join(os.path.dirname(os.path.abspath(db_path)), "backups")
    os.makedirs(out, exist_ok=True)
    stamp = datetime.now(TZ).strftime("%Y%m%d_%H%M%S")
    dest = os.path.join(out, f"startup_{stamp}.db")
    try:
        shutil.copy2(db_path, dest)
        log.info("Startup zaxira: %s", dest)
        _prune_backups(out, "startup_", _STARTUP_BACKUP_KEEP)
        return dest
    except OSError as exc:
        log.error("Startup zaxira xato: %s", exc)
        return None


def heal_sqlite_if_needed(db_path: str) -> bool:
    """WAL aralashuvi / buzilgan DB: wal-shm o'chirish, zaxira yoki emergency nusxa."""
    import sqlite3

    path = os.path.abspath(db_path)
    ensure_data_dir(path)

    for suffix in ("-wal", "-shm"):
        try:
            os.remove(path + suffix)
        except OSError:
            pass

    def _integrity_ok(target: str) -> bool:
        try:
            con = sqlite3.connect(target)
            ok = con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            con.close()
            return ok
        except sqlite3.DatabaseError:
            return False

    if os.path.isfile(path) and _integrity_ok(path):
        return True

    backup_dir = os.path.join(os.path.dirname(path), "backups")
    candidates: list[str] = []
    if os.path.isdir(backup_dir):
        for name in sorted(os.listdir(backup_dir), reverse=True):
            if name.endswith(".db") and (
                name.startswith("startup_") or name.startswith("data.db.")
            ):
                candidates.append(os.path.join(backup_dir, name))

    app_root = os.path.dirname(os.path.abspath(__file__))
    candidates.extend(
        [
            os.path.join(app_root, "assets", "emergency", "hub_emergency.sqlite"),
            os.path.join(app_root, "assets", "emergency", "data.db"),
        ]
    )

    for src in candidates:
        if not os.path.isfile(src) or os.path.abspath(src) == path:
            continue
        if not _integrity_ok(src):
            continue
        try:
            shutil.copy2(src, path)
            for suffix in ("-wal", "-shm"):
                try:
                    os.remove(path + suffix)
                except OSError:
                    pass
            log.warning("DB heal: tiklandi — %s", src)
            return _integrity_ok(path)
        except OSError as exc:
            log.warning("DB heal xato %s: %s", src, exc)
    emergency = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "assets",
        "emergency",
        "hub_emergency.sqlite",
    )
    if os.path.isfile(emergency) and os.path.abspath(emergency) != path:
        try:
            if os.path.isfile(path):
                os.remove(path)
            shutil.copy2(emergency, path)
            for suffix in ("-wal", "-shm"):
                try:
                    os.remove(path + suffix)
                except OSError:
                    pass
            if _integrity_ok(path):
                log.warning("DB heal: majburiy emergency nusxa — %s", emergency)
                return True
        except OSError as exc:
            log.warning("DB heal majburiy xato: %s", exc)
    log.critical("DB heal: tiklash manbasi topilmadi — %s", path)
    return False


def bootstrap_persistence(
    db_path: str,
    *,
    legacy_names: tuple[str, ...] = ("data.db",),
) -> dict:
    """Ishga tushishda: papka, migratsiya, zaxira, volume ogohlantirish."""
    path = os.path.abspath(db_path)
    ensure_data_dir(path)
    heal_sqlite_if_needed(path)
    migrated_from = migrate_legacy_db(path, *legacy_names)
    backup_file = startup_sqlite_backup(path)
    volume = has_railway_volume()
    if not volume and path.startswith("/data"):
        log.critical(
            "RAILWAY VOLUME YO'Q — deploydan keyin /data o'chadi! "
            "Railway: Service -> Volumes -> Add -> Mount path /data"
        )
    return {
        "db_path": path,
        "volume": volume,
        "migrated_from": migrated_from,
        "startup_backup": backup_file,
    }


def persistence_status_line(db_path: str) -> str:
    vol = has_railway_volume()
    mount = os.getenv("RAILWAY_VOLUME_MOUNT_PATH", "") or "—"
    size = os.path.getsize(db_path) if os.path.isfile(db_path) else 0
    return (
        f"DB: {db_path} ({size // 1024} KB) · "
        f"Volume: {'✅' if vol else '❌'} ({mount})"
    )
