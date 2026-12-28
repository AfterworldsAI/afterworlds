"""Play the CRD Issue 15d (#231) M1 Owner playtest by hand. Local only.

    venv\\Scripts\\python.exe review-15d-m1/m1-owner-play/play.py [--port 8015]

Builds a temporary published store of the certified release
(``capability.CERTIFIED_RELEASE``; minutes; or copies ``--store`` or
the one named by ``CRD21_G1_STORE``), serves the real app on 127.0.0.1 with a scripted
GameMaster and scripted dice, and walks you through the story. Press Enter
to keep a default; any other answer is your choice. See README.md here.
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
    # Without a built frontend no browser request can ever arrive, so the
    # runner would wait forever: offer the terminal only.
    while key == "mode" and not INDEX.is_file():
        answer = input("  ? Only terminal play is available (no built frontend) [t]: ")
        if answer.strip() in ("", "t"):
            return "t"
        print(
            "    Browser mode needs frontend/dist/index.html. To use it, quit"
            " (Ctrl+C), run `npm --prefix frontend run build`, then run play.py"
            " again. Press Enter to play in the terminal."
        )
    shown = f" [{default}]" if default else ""
    return input(f"  ? {question}{shown}: ")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8015)
    parser.add_argument("--store", type=Path, help="a built published store.db")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]

    from scripts.e2e_rpg_server import build_store
    from tests.ingestion.mechanical.m1_owner_play import run

    cached = args.store or os.environ.get("CRD21_G1_STORE")
    if cached:
        store = Path(cached)
    else:
        print("Building the published store (a few minutes)...", flush=True)
        store = Path(tempfile.mkdtemp(prefix="afterworlds-m1-store-")) / "store.db"
        build_store(store)
        print(f"Built. Next time, skip the build with --store {store}", flush=True)
    work = Path(tempfile.mkdtemp(prefix="afterworlds-m1-owner-play-"))
    try:
        game = run(store, ask, print, work, port=args.port)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return 1 if any(ok is False for _, ok in game.results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
