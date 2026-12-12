"""Lider blok CSS o‘lchamlari (avatar 96–112px)."""

from pathlib import Path


def test_gap_leader_avatar_size_in_css():
    css = (Path(__file__).resolve().parents[1] / "assets" / "report" / "report.css").read_text(
        encoding="utf-8"
    )
    assert ".ranking-gap-avatar {" in css
    assert "112px" in css
    assert ".ranking-gap-avatar-ring" in css
    assert "120px" in css