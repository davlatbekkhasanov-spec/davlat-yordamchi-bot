"""Ishga tushganda: tiklash, hub tuzatish, admin xabari."""

from __future__ import annotations

import logging
import os
import sqlite3
from typing import Any

from persist_data import has_railway_volume, persistence_status_line

log = logging.getLogger(__name__)


def collect_db_stats(db_path: str) -> dict[str, Any]:
    stats: dict[str, Any] = {
        "db_path": db_path,
        "size_kb": 0,
        "reports": 0,
        "hub_events": 0,
        "links": 0,
        "volume": has_railway_volume(),
        "mount": os.getenv("RAILWAY_VOLUME_MOUNT_PATH", "") or "—",
    }
    if not os.path.isfile(db_path):
        return stats
    stats["size_kb"] = os.path.getsize(db_path) // 1024
    try:
        conn = sqlite3.connect(db_path)
        stats["reports"] = int(conn.execute("SELECT COUNT(*) FROM reports").fetchone()[0] or 0)
        stats["hub_events"] = int(
            conn.execute("SELECT COUNT(*) FROM cross_bot_events").fetchone()[0] or 0
        )
        stats["links"] = int(
            conn.execute("SELECT COUNT(*) FROM employee_links").fetchone()[0] or 0
        )
        conn.close()
    except sqlite3.Error as exc:
        stats["error"] = str(exc)
    return stats


def format_startup_admin_message(stats: dict, maintenance: dict) -> str:
    vol = "✅" if stats.get("volume") else "❌"
    lines = [
        "🚀 <b>Бот запущен</b>",
        "",
        f"💾 {html_esc(persistence_status_line(stats.get('db_path', '')))}",
        f"📊 Отчёты: <b>{stats.get('reports', 0)}</b>",
        f"🔗 Записи Hub: <b>{stats.get('hub_events', 0)}</b>",
        f"👥 Привязанные сотрудники: <b>{stats.get('links', 0)}</b>",
        f"📦 Volume: {vol} ({html_esc(str(stats.get('mount', '—')))})",
    ]

    br = maintenance.get("baseline") or {}
    if br.get("restored"):
        lines.append(
            f"♻️ Baseline восстановлен: {br.get('before', 0)} → {br.get('after', 0)} отчётов"
        )
    hp = maintenance.get("hub_purge") or 0
    if hp:
        lines.append(f"🧹 Hub purge: удалено неверных записей {hp}")
    hres = maintenance.get("hub_restore") or 0
    if hres:
        lines.append(f"♻️ Hub restore: восстановлено записей {hres}")
    rmr = maintenance.get("ranking_minus_reset") or {}
    if isinstance(rmr, dict) and not rmr.get("skipped") and (
        rmr.get("hub_events") or rmr.get("penalties")
    ):
        lines.append(
            f"🧹 Очистка минусов: hub {rmr.get('hub_events', 0)}, "
            f"jarima {rmr.get('penalties', 0)}"
        )
    hr = maintenance.get("hub_repair") or 0
    if hr:
        lines.append(f"🔧 Hub repair: исправлено групп {hr}")

    reports = int(stats.get("reports") or 0)
    if stats.get("volume") and reports < 80:
        lines.extend(
            [
                "",
                "⚠️ <b>БД пока мало</b> — отправьте backup JSON или /repairhub",
            ]
        )
    elif stats.get("volume") and reports >= 80:
        lines.extend(
            [
                "",
                "✅ Данные на месте. После деплоя сохранятся.",
            ]
        )
    elif not stats.get("volume"):
        lines.extend(
            [
                "",
                "⚠️ Нет Volume — смонтируйте /data!",
            ]
        )

    lines.append("")
    lines.append(
        "📐 Таблица дневных очков внутри основного PNG-отчёта (одно сообщение)."
    )
    return "\n".join(lines)


def html_esc(text: str) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


async def run_startup_maintenance(db_path: str) -> dict[str, Any]:
    """Baseline, purge, hub repair — ketma-ket."""
    from baseline_restore import ensure_baseline_restored
    from hub_corrections import (
        apply_faceid_history_reset,
        apply_hub_purges,
        apply_hub_restores,
        apply_ranking_minus_reset_before_today,
    )
    from hub_reports_sync import replay_hub_categories_all_days
    from hub_repair import repair_hub_db
    from yordamchi_push import today_iso

    out: dict[str, Any] = {}
    out["baseline"] = ensure_baseline_restored(db_path)
    try:
        out["hub_purge"] = await apply_hub_purges()
    except Exception:
        log.exception("hub purge")
        out["hub_purge"] = 0
    try:
        out["faceid_history_reset"] = await apply_faceid_history_reset(db_path)
    except Exception:
        log.exception("faceid history reset")
        out["faceid_history_reset"] = 0
    try:
        out["ranking_minus_reset"] = await apply_ranking_minus_reset_before_today(db_path)
    except Exception:
        log.exception("ranking minus reset")
        out["ranking_minus_reset"] = 0
    try:
        out["hub_restore"] = await apply_hub_restores()
    except Exception:
        log.exception("hub restore")
        out["hub_restore"] = 0
    try:
        fixes = repair_hub_db(db_path, apply=True)
        out["hub_repair"] = len(fixes)
    except Exception:
        log.exception("hub repair")
        out["hub_repair"] = 0
    try:
        days_n, sync_n = await replay_hub_categories_all_days()
        out["hub_reports_sync"] = {"days": days_n, "employees": sync_n}
    except Exception:
        log.exception("hub reports sync")
        out["hub_reports_sync"] = 0
    out["stats"] = collect_db_stats(db_path)
    return out
