"""HTTP: ingest + brauzer preview."""

from __future__ import annotations

import logging
import os

from aiohttp import web

from cross_bot_hub import faceid_events_in_range_sync, hub_secret_ok, navbatchi_summary_for_day_sync, record_event
from active_sessions import process_session_ingest
from analytics_web import register_analytics_routes
from live_web import register_live_routes
from preview_web import register_preview_routes

log = logging.getLogger(__name__)


async def handle_ingest(request: web.Request) -> web.Response:
    raw_secret = (
        request.headers.get("X-Hub-Secret", "")
        or request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    )
    if not hub_secret_ok(raw_secret):
        log.warning("Hub ingest unauthorized from %s", request.remote)
        return web.json_response({"ok": False, "message": "unauthorized"}, status=401)

    try:
        data = await request.json()
    except Exception:
        log.warning("Hub ingest invalid json from %s", request.remote)
        return web.json_response({"ok": False, "message": "invalid json"}, status=400)

    def _pick(*keys: str) -> str:
        for k in keys:
            if k in data and data.get(k) not in (None, ""):
                return str(data.get(k))
        return ""

    try:
        tg_id = int(_pick("tg_id", "telegram_id", "user_id", "chat_id"))
    except (TypeError, ValueError):
        log.warning("Hub ingest tg_id missing: keys=%s", sorted(list(data.keys()))[:12])
        return web.json_response({"ok": False, "message": "tg_id required"}, status=400)

    from employee_registry import canonical_tg_id

    tg_id = int(canonical_tg_id(tg_id) or tg_id)
    data = dict(data)
    data["tg_id"] = tg_id

    bot_key = _pick("bot_key", "bot", "key", "source").strip()
    summary = _pick("summary", "text", "message", "result").strip()
    day = _pick("day", "date", "day_iso").strip()

    event_type = _pick("event_type", "session_event").strip().lower()
    summary_l = summary.lower()
    is_session = (
        bool(event_type)
        or "[SESSION:" in summary.upper()
        or "jonli sessiya" in summary_l
    )

    if not bot_key:
        log.warning("Hub ingest bot_key missing")
        return web.json_response({"ok": False, "message": "bot_key required"}, status=400)

    if is_session:
        await process_session_ingest(data)
        if not summary:
            log.info("Hub session ingest: tg=%s bot=%s event=%s", tg_id, bot_key, event_type or "auto")
            return web.json_response({"ok": True, "session": True})

    if not summary:
        log.warning("Hub ingest summary missing: bot_key=%s", bot_key)
        return web.json_response({"ok": False, "message": "summary required"}, status=400)

    await record_event(tg_id=tg_id, day=day, bot_key=bot_key, summary=summary)
    log.info("Hub ingest ok: tg=%s bot=%s day=%s", tg_id, bot_key, day or "auto")
    return web.json_response({"ok": True})


async def handle_health(_request: web.Request) -> web.Response:
    return web.json_response({"ok": True, "service": "yordamchi-hub"})


async def handle_faceid_events(request: web.Request) -> web.Response:
    raw_secret = (
        request.headers.get("X-Hub-Secret", "")
        or request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        or request.query.get("token", "")
    )
    if not hub_secret_ok(raw_secret):
        return web.json_response({"ok": False, "message": "unauthorized"}, status=401)

    from_day = (request.query.get("from") or request.query.get("from_day") or "").strip()
    to_day = (request.query.get("to") or request.query.get("to_day") or "").strip()
    if not from_day or not to_day:
        return web.json_response({"ok": False, "message": "from and to required"}, status=400)

    try:
        rows = faceid_events_in_range_sync(from_day, to_day)
        return web.json_response({"ok": True, "from": from_day, "to": to_day, "events": rows})
    except Exception as e:
        log.exception("faceid events export")
        return web.json_response({"ok": False, "message": str(e)}, status=500)


async def handle_navbatchi_lookup(request: web.Request) -> web.Response:
    raw_secret = (
        request.headers.get("X-Hub-Secret", "")
        or request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        or request.query.get("token", "")
    )
    if not hub_secret_ok(raw_secret):
        return web.json_response({"ok": False, "message": "unauthorized"}, status=401)

    day = (request.query.get("day") or "").strip()
    try:
        tg_id = int(request.query.get("tg_id") or 0)
    except (TypeError, ValueError):
        tg_id = 0
    if not day or not tg_id:
        return web.json_response({"ok": False, "message": "day and tg_id required"}, status=400)

    try:
        summary = navbatchi_summary_for_day_sync(tg_id, day)
        return web.json_response({"ok": True, "tg_id": tg_id, "day": day, "summary": summary})
    except Exception as e:
        log.exception("navbatchi lookup")
        return web.json_response({"ok": False, "message": str(e)}, status=500)


def make_app() -> web.Application:
    app = web.Application()
    app.router.add_post("/ingest", handle_ingest)
    app.router.add_get("/health", handle_health)
    app.router.add_get("/hub/faceid-events", handle_faceid_events)
    app.router.add_get("/hub/navbatchi", handle_navbatchi_lookup)
    register_preview_routes(app)
    register_analytics_routes(app)
    register_live_routes(app)
    return app


async def start_ingest_server() -> web.AppRunner | None:
    port = int(os.getenv("PORT", os.getenv("HUB_PORT", "8080")) or 8080)
    app = make_app()
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    secret = os.getenv("YORDAMCHI_HUB_SECRET", "").strip()
    log.info(
        "HTTP :%s — /health /preview /analytics /live%s",
        port,
        " /ingest" if secret else " (ingest o'chiq: SECRET yo'q)",
    )
    return runner
