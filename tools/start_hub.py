"""Container entry: optional DB recover + seed, then run bot."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    recover = ROOT / "tools" / "recover_db_and_seed_photos.py"
    bot = ROOT / "bot.py"
    r = subprocess.run([sys.executable, str(recover)], check=False)
    if r.returncode != 0:
        return r.returncode
    os.execv(sys.executable, [sys.executable, str(bot)])


if __name__ == "__main__":
    raise SystemExit(main())