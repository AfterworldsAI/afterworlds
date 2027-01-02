"""Play the CRD Issue 15d (#231) M2 Owner route by hand. Local only.

    venv\\Scripts\\python.exe review-15d-m2/m2-owner-play/play.py [--port 8025]
        [--party vale] [--to-level-5]

Builds a temporary published store of the selected release
(``capability.CERTIFIED_RELEASE``; minutes), or copies ``--store`` or the one
named by ``M2_OWNER_STORE``. Serves the real app on 127.0.0.1 with a
scripted GameMaster and scripted backend dice, and walks you through one
story: the M2 route's party, fight, rests, climb and reload. Steps the
release refuses (today the fight, so the XP settlement and level 2) are
listed as BLOCKED, never passed. Press Enter to keep a default. See
README.md here.

This is not the M1 playtest: it has its own port (8025), its own story
("M2 Ford") and its own prompts, each naming the window to act in.
No live provider, no network, no user store: everything lives in a temp
directory.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
INDEX = ROOT / "frontend" / "dist" / "index.html"


def ask(key: str, question: str, default: str) -> str:
    # Without a built frontend no browser request can arrive: terminal only.
    while key == "mode" and not INDEX.is_file():
        answer = input("  [THIS WINDOW] Only terminal play is available [t]: ")
        if answer.strip() in ("", "t"):
            return "t"
        print(
            "    Browser mode needs frontend/dist/index.html. Quit (Ctrl+C), run"
            " `npm --prefix frontend run build`, then run play.py again."
        )
    shown = f" [{default}]" if default else ""
    return input(f"  ? {question}{shown}: ")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8025)
    parser.add_argument("--store", type=Path, help="a built published store.db")
    parser.add_argument(
        "--to-level-5",
        action="store_true",
        help="after the reload at level 2, play on to level 5 (E6-E23, two"
        " more restarts; long: most Turns are scripted)",
    )
    parser.add_argument(
        "--party",
        choices=("ford", "vale"),
        default="ford",
        help="ford: Brakka, Wren and Oska (Fighter, Rogue, Barbarian); vale:"
        " Sorrel, Tova and Kesh (Monk, Paladin, Ranger), story 'M2 Vale'",
    )
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]

    from scripts.e2e_rpg_server import build_store

    if args.party == "vale":
        from tests.ingestion.mechanical.m2_alt_play import run
    else:
        from tests.ingestion.mechanical.m2_owner_play import run

    cached = args.store or os.environ.get("M2_OWNER_STORE")
    if cached:
        store = Path(cached)
    else:
        print("Building the published store (a few minutes)...", flush=True)
        store = Path(tempfile.mkdtemp(prefix="afterworlds-m2-store-")) / "store.db"
        build_store(store)
        print(f"Built. Next time, skip the build with --store {store}", flush=True)
    work = Path(tempfile.mkdtemp(prefix="afterworlds-m2-owner-play-"))
    try:
        game = run(store, ask, print, work, port=args.port, extended=args.to_level_5)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return 1 if game.failed() else 0


if __name__ == "__main__":
    raise SystemExit(main())
