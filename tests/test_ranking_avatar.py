"""Lider avatar va initials."""

import base64

from ranking_avatar import employee_display_initials, leader_avatar_fields


def test_initials_two_part_name():
    assert employee_display_initials("Sagdullaev Yunus") == "SY"
    assert employee_display_initials("Rajabov Asadbek") == "RA"


def test_initials_single_word():
    assert employee_display_initials("Yunus") == "YU"


def test_avatar_data_uri():
    png = b"\x89PNG\r\n\x1a\n" + b"x" * 20
    fields = leader_avatar_fields("Test User", png)
    assert fields["has_photo"] is True
    assert fields["avatar_src"].startswith("data:image/png;base64,")
    assert base64.b64decode(fields["avatar_src"].split(",", 1)[1]) == png


def test_placeholder_without_photo():
    fields = leader_avatar_fields("Sagdullaev Yunus", None)
    assert fields["has_photo"] is False
    assert fields["avatar_src"] is None
    assert fields["initials"] == "SY"