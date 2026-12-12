"""Reyting: bugun markirovka faqat reports (5:1), tarixda legacy bot 1:1 poz."""

from datetime import date

import asyncio

from ranking_broadcast import _martekovka_poz, _bot_points_in_period


def test_martekovka_poz_parse():
    assert _martekovka_poz("Markirovka: poz 1000") == 1000
    assert _martekovka_poz("") == 0


def test_bot_period_skips_today_martekovka_event(monkeypatch):
    ref = date(2026, 12, 12)
    calls: list[str] = []

    async def _fake_fetch(_tg_ids, day_iso):
        calls.append(day_iso)
        if day_iso == "2026-12-12":
            return {"martekovka": "Markirovka: poz 1000"}
        return {"martekovka": "Markirovka: poz 50"}

    monkeypatch.setattr("ranking_broadcast.fetch_merged_latest_by_bot", _fake_fetch)

    async def _run():
        return await _bot_points_in_period({1}, ["2026-12-11", "2026-12-12"], ref_date=ref)

    pts, _ = asyncio.run(_run())
    assert pts == 50
    assert "2026-12-12" in calls