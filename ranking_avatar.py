"""Lider kartasi uchun avatar (rasm yoki initials)."""

from __future__ import annotations

import base64
import re


def _image_mime(data: bytes) -> str:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:3] == b"GIF":
        return "image/gif"
    if data[:4] == b"RIFF" and len(data) > 12 and data[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


def employee_display_initials(name: str) -> str:
    raw = (name or "").strip()
    if not raw:
        return "?"
    parts = [p for p in re.split(r"[\s]+", raw) if p]
    if len(parts) >= 2:
        return (parts[0][:1] + parts[1][:1]).upper()
    return parts[0][:2].upper() if parts else "?"


def leader_avatar_fields(name: str, avatar: bytes | None) -> dict:
    initials = employee_display_initials(name)
    if avatar:
        mime = _image_mime(avatar)
        b64 = base64.b64encode(avatar).decode("ascii")
        return {
            "has_photo": True,
            "avatar_src": f"data:{mime};base64,{b64}",
            "initials": initials,
        }
    return {
        "has_photo": False,
        "avatar_src": None,
        "initials": initials,
    }