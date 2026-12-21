#!/usr/bin/env python
"""E2E only -- the CRD Issue 15d (#231) M1 Owner playtest, driven by a browser.

Runs ``tests/ingestion/mechanical/m1_owner_play.run`` (the runner behind
``review-15d-m1/m1-owner-play/play.py``) in browser mode: the same real
``create_app`` on 127.0.0.1:``--port``, the same scripted GameMaster, dice and
in-memory keyring, the same disposable store copy and the same checks. Only
its prompts change hands: instead of waiting for Enter, each one waits on a
loopback control server (``--control-port``), so ``frontend/e2e/
m1-owner-play.spec.ts`` performs the player's action in the built app and
then answers.

Control routes (127.0.0.1 only, never part of the app):

* ``GET /health`` -- up once the runner has started;
* ``GET /prompt`` -- ``{"seq", "key", "question", "default"}`` for the open
  prompt, ``{"seq", "busy": true}`` between prompts, or ``{"done": true,
  "results": [[label, ok]...], "log": [...]}`` when the story is over;
* ``POST /answer`` -- ``{"seq", "answer"}`` ("" keeps the default).

Usage (repository root, ``src`` and the root on ``PYTHONPATH``)::

    python scripts/e2e_m1_play_server.py --port 8007 --control-port 8008

``CRD21_G1_STORE`` may name an already built published store to copy (local
iteration only); otherwise one is built fresh (minutes).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


class Channel:
    """One open prompt at a time, answered over HTTP."""

    def __init__(self) -> None:
        self.cond = threading.Condition()
        self.seq = 0
        self.prompt: dict[str, Any] | None = None
        self.answer: str | None = None
        self.done: dict[str, Any] | None = None
        self.log: list[str] = []

    def ask(self, key: str, question: str, default: str) -> str:
        if key == "mode":
            return "b"
        with self.cond:
            self.seq += 1
            self.prompt = {
                "seq": self.seq,
                "key": key,
                "question": question,
                "default": default,
            }
            self.answer = None
            self.cond.wait_for(lambda: self.answer is not None)
            answer, self.prompt = self.answer, None
        return answer or ""

    def out(self, line: str) -> None:
        print(line, flush=True)
        self.log.append(line)

    def state(self) -> dict[str, Any]:
        with self.cond:
            if self.done is not None:
                return self.done
            return self.prompt or {"seq": self.seq, "busy": True}

    def reply(self, seq: int, answer: str) -> bool:
        with self.cond:
            if self.prompt is None or self.prompt["seq"] != seq:
                return False
            self.answer = answer
            self.cond.notify_all()
            return True


def serve_control(channel: Channel, port: int) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code: int, body: Any) -> None:
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/health":
                self._send(200, {"ok": True})
            elif self.path == "/prompt":
                self._send(200, channel.state())
            else:
                self._send(404, {})

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/answer":
                self._send(404, {})
                return
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            ok = channel.reply(int(body["seq"]), str(body.get("answer", "")))
            self._send(200 if ok else 409, {"accepted": ok})

        def log_message(self, *args: Any) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8007)
    parser.add_argument("--control-port", type=int, default=8008)
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    if not (ROOT / "frontend" / "dist" / "index.html").is_file():
        raise SystemExit("frontend/dist is not built: npm --prefix frontend run build")

    from scripts.e2e_rpg_server import build_store
    from tests.ingestion.mechanical.m1_owner_play import run

    base = Path(tempfile.mkdtemp(prefix="afterworlds-e2e-m1-"))
    cached = os.environ.get("CRD21_G1_STORE")
    if cached:
        store = Path(cached)  # run() copies it; never written
    else:
        store = base / "built" / "store.db"
        store.parent.mkdir()
        build_store(store)
    work = base / "play"
    work.mkdir()
    channel = Channel()
    control = serve_control(channel, args.control_port)
    game = run(store, channel.ask, channel.out, work, port=args.port)
    with channel.cond:
        channel.done = {
            "done": True,
            "results": [[label, ok] for label, ok in game.results],
            "log": channel.log,
        }
    # Stay up for the spec to read the outcome; Playwright stops this process.
    threading.Event().wait()
    control.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
