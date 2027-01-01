#!/usr/bin/env python
"""E2E only -- the #231 M2 Owner route, driven by a browser.

Runs ``tests/ingestion/mechanical/m2_owner_play.run`` (the runner behind
``play.py``) in browser mode: the same real ``create_app``, scripted
GameMaster, dice and checks, on a disposable copy of ``M2_OWNER_STORE``. Each
prompt waits on M1's loopback control channel (``scripts/e2e_m1_play_server``:
``GET /health``, ``GET /prompt``, ``POST /answer``), so
``frontend/e2e/m2-owner-play.spec.ts`` does the player's part in the built
app and then answers.

    set M2_OWNER_STORE=.claude-pr\\m2-owner\\store30\\store.db
    python review-15d-m2/m2-owner-play/e2e_server.py --port 8027 --control-port 8028
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import threading
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8027)
    parser.add_argument("--control-port", type=int, default=8028)
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    if not (ROOT / "frontend" / "dist" / "index.html").is_file():
        raise SystemExit("frontend/dist is not built: npm --prefix frontend run build")
    store = os.environ.get("M2_OWNER_STORE")
    if not store or not Path(store).is_file():
        raise SystemExit(
            "M2_OWNER_STORE must name a built store of the selected release"
        )

    from scripts.e2e_m1_play_server import Channel, serve_control
    from tests.ingestion.mechanical.m2_owner_play import run

    work = Path(tempfile.mkdtemp(prefix="afterworlds-e2e-m2-"))
    channel = Channel()  # answers "b" (browser) to the mode prompt itself
    control = serve_control(channel, args.control_port)
    # The spec enters each suggested default; the runner verifies every entry
    # in the ledger, so its default-dependent checks stay checked.
    try:
        game = run(
            Path(store),
            channel.ask,
            channel.out,
            work,
            port=args.port,
            follows_hints=True,
        )
        outcome: dict[str, object] = {
            "results": [[label, ok] for label, ok in game.results],
            "blocked": [[step, why] for step, why in game.blocked],
        }
    except BaseException:  # reported to the spec at once, never hidden
        channel.out(traceback.format_exc())
        outcome = {"crashed": traceback.format_exc(), "results": [], "blocked": []}
    with channel.cond:
        channel.done = {"done": True, **outcome, "log": channel.log}
    # Stay up for the spec to read the outcome; Playwright stops this process.
    threading.Event().wait()
    control.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
