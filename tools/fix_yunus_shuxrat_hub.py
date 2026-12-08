#!/usr/bin/env python3
"""Run hub_yunus_shuxrat_fix against DB (local or Railway: railway run python tools/...)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from hub_yunus_shuxrat_fix import repair_yunus_shuxrat_attribution  # noqa: E402


def main() -> None:
    db = sys.argv[1] if len(sys.argv) > 1 else __import__("os").environ.get("DB_PATH", "/data/data.db")
    apply = "--dry-run" not in sys.argv
    res = repair_yunus_shuxrat_attribution(db, apply=apply)
    print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()