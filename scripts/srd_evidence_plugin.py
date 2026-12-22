"""Pytest plugin recording, per exact node ID, what collected and how each test
ended: the one classifier behind the SRD inventory's proof evidence.

Loaded two ways, with the same code:

* ``srd_inventory.run_evidence`` (local fallback) copies this file into a
  temporary directory and runs only the linked proof tests: ``SRD_EVIDENCE_WANT``
  names a JSON list of node IDs, and everything else is deselected.
* Each CI shard copies it into a directory of its own on ``PYTHONPATH`` (so
  nothing else in ``scripts/`` becomes importable) and loads it with
  ``-p srd_evidence_plugin`` and no ``SRD_EVIDENCE_WANT``: nothing is
  deselected, and the shard's real outcomes are recorded for the gate job to
  reuse (``srd_inventory.shard_evidence``).

Writes ``SRD_EVIDENCE_OUT`` (when set) at session end. Imports only pytest and
the standard library, since it loads before the rest of the session.
"""

from __future__ import annotations

import json
import os
import subprocess
from typing import Any

import pytest

STATE: dict[str, Any] = {
    "collected": [],
    "broken": [],
    "outcomes": {},
    # Seconds per node, setup + call + teardown: the next shard weights.
    "durations": {},
}


def _want() -> set[str] | None:
    path = os.environ.get("SRD_EVIDENCE_WANT")
    if not path:
        return None
    with open(path, encoding="utf-8") as f:
        return set(json.load(f))


WANT = _want()
# Read at load, before any test can chdir or change the environment.
OUT = (
    os.path.abspath(os.environ["SRD_EVIDENCE_OUT"])
    if os.environ.get("SRD_EVIDENCE_OUT")
    else None
)
STAMP = {
    "run_id": os.environ.get("GITHUB_RUN_ID"),
    "run_attempt": os.environ.get("GITHUB_RUN_ATTEMPT"),
    "shard": os.environ.get("SRD_EVIDENCE_SHARD"),
}


def pytest_collectreport(report: Any) -> None:
    if report.failed:
        STATE["broken"].append(report.nodeid)


# Last, so ``--deselect`` and ``-k`` have already removed what will not run.
@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(session: Any, config: Any, items: list[Any]) -> None:
    STATE["collected"].extend(i.nodeid for i in items)
    if WANT is None:
        return
    config.hook.pytest_deselected(items=[i for i in items if i.nodeid not in WANT])
    items[:] = [i for i in items if i.nodeid in WANT]


def pytest_runtest_logreport(report: Any) -> None:
    out = STATE["outcomes"]
    durations = STATE["durations"]
    durations[report.nodeid] = durations.get(report.nodeid, 0.0) + report.duration
    if report.failed:
        out[report.nodeid] = "failed"
    elif out.get(report.nodeid) == "failed":
        pass
    elif report.skipped or hasattr(report, "wasxfail"):
        out[report.nodeid] = "skipped"
    elif report.when == "call" and report.nodeid not in out:
        out[report.nodeid] = "passed"


def _commit(root: str) -> str | None:
    done = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True
    )
    return done.stdout.strip() if done.returncode == 0 else None


def pytest_sessionfinish(session: Any) -> None:
    if OUT is None:
        return
    # Who produced these outcomes: the checked-out commit, the CI run and the
    # shard. The gate refuses any file whose stamp is not its own run's.
    STATE["stamp"] = {"commit": _commit(str(session.config.rootpath)), **STAMP}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(STATE, f)
