"""Link evidence to the 71 M1 creation/advancement rows and record a reviewed
disposition for the duplicate Heroic Inspiration finding (CRD Issue 15d,
#231 milestone 1). Inventory schema unchanged; nothing closes.

    venv/Scripts/python.exe review-15d-m1/m1-proofs/refresh.py \
        [--collect | --dry | --status | --write]

The row table is ``rows.py`` (data only). One table drives both the links and
``STATUS.md``, so they cannot drift.

* A row whose status links tests gains ``proof`` (the header's binding, its
  own ``digest``, the tests) and a ``note`` with an ``Open:`` residual. It
  must be ``open`` with no ``proof`` and no ``note``, or hold exactly what
  this script would write (idempotent).
* A row with no concrete proof is not touched; ``STATUS.md`` says why.
* ``glossary.heroic_inspiration/heroic_inspiration`` already holds another
  batch's proof and note. Its plan is additive: the tests are unioned and the
  one ``Open:`` sentence about the give-away is replaced; it refuses unless
  that exact sentence (or its replacement) is present.

Every linked ID must appear in pytest's own collection of the linked files.
The rows stay ``open``, so ``srd_inventory.check`` reports them ``pending``.

``--collect`` (default) collects and plans. ``--dry`` also runs
``srd_inventory.check`` with every linked ID assumed passed, against baseline
``HEAD``. ``--status`` rewrites ``STATUS.md`` only. None of these writes the
inventory and none is evidence. ``--write`` is the integration owner's run.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import os
import subprocess
import sys
from collections import Counter
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "src"))

from afterworlds.pipeline.rpg import srd_inventory as inv  # noqa: E402

_spec = importlib.util.spec_from_file_location("m1_proofs_rows", HERE / "rows.py")
assert _spec and _spec.loader  # noqa: S101 - a fixed path beside this file
data = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(data)

#: Statuses that link tests; every other status leaves the row untouched.
LINKING = ("linked", "partial")
STATUSES = (*LINKING, "gap", "no_play_mechanic", "out_of_m1", "record")
#: Not "on the selected C26": some linked witnesses pin a historical index.
TAG = "M1 creation/advancement evidence (adapter 15b-d20-27)"


def _scope(row: Mapping[str, Any]) -> bool:
    return bool(
        row["kind"] in ("character_creation", "character_advancement")
        and row["milestone"] == "M1"
    )


def note(entry: Mapping[str, Any]) -> str:
    return (
        f"Evidence for the {TAG} ({entry['covers']}): {entry['why']} "
        f"Open: {entry['residual']} Not playable: M1 closes no row."
    )


def _proof(header: Mapping[str, Any], row: Mapping[str, Any], tests: list[str]) -> Any:
    proof = {k: header[k] for k in inv._PROOF_BINDING}  # noqa: SLF001
    return proof | {
        "override_set_uuid": header["override_set_uuid"],
        "digest": row["digest"],
        "tests": sorted(tests),
    }


def plan(
    inventory: Mapping[str, Any], collected: set[str]
) -> dict[str, dict[str, Any]]:
    """The 71 rows' ``proof`` and ``note`` where linked; refuses on drift."""
    header = inventory["header"]
    rows = {r["id"]: r for r in inventory["rows"] if _scope(r)}
    if set(rows) != set(data.ROWS):
        raise SystemExit(
            f"scope drift: unreviewed {sorted(set(rows) - set(data.ROWS))}, "
            f"gone {sorted(set(data.ROWS) - set(rows))}"
        )
    planned: dict[str, dict[str, Any]] = {}
    for ident, entry in data.ROWS.items():
        if entry["status"] not in STATUSES:
            raise SystemExit(f"{ident}: unknown status {entry['status']}")
        tests = list(entry.get("tests") or ())
        if (entry["status"] in LINKING) != bool(tests):
            raise SystemExit(f"{ident}: {entry['status']} with {len(tests)} tests")
        if not tests:
            continue
        if missing := [t for t in tests if t not in collected]:
            raise SystemExit(f"{ident}: links do not collect: {missing}")
        row = rows[ident]
        if row["disposition"] != "open":
            raise SystemExit(f"{ident} is {row['disposition']}, not open")
        new = {"proof": _proof(header, row, tests), "note": note(entry)}
        if any(k in row for k in new) and {k: row.get(k) for k in new} != new:
            raise SystemExit(f"{ident} already holds another proof or note")
        planned[ident] = new
    return planned


def plan_heroic_inspiration(
    inventory: Mapping[str, Any], collected: set[str]
) -> dict[str, dict[str, Any]]:
    """Additive: union the disposition's tests, replace the give-away sentence."""
    hi = data.HEROIC_INSPIRATION
    [row] = [r for r in inventory["rows"] if r["id"] == hi["id"]]
    if row["disposition"] != "open" or not row.get("proof"):
        raise SystemExit(f"{hi['id']}: expected an open row holding a proof")
    if missing := [t for t in hi["tests"] if t not in collected]:
        raise SystemExit(f"{hi['id']}: links do not collect: {missing}")
    text = row["note"]
    if hi["replace"] not in text and hi["with"] not in text:
        raise SystemExit(f"{hi['id']}: the give-away sentence moved; review again")
    proof = copy.deepcopy(row["proof"])
    if proof.get("digest") != row["digest"]:
        raise SystemExit(f"{hi['id']}: its proof is bound to another digest")
    proof["tests"] = sorted({*proof["tests"], *hi["tests"]})
    return {hi["id"]: {"proof": proof, "note": text.replace(hi["replace"], hi["with"])}}


def apply(inventory: Mapping[str, Any], planned: Mapping[str, Any]) -> dict[str, Any]:
    """*inventory* with *planned* applied; refuses if anything else moved."""
    result = copy.deepcopy(dict(inventory))
    for row in result["rows"]:
        if row["id"] in planned:
            row.update(copy.deepcopy(planned[row["id"]]))
    before = {r["id"]: r for r in inventory["rows"] if r["id"] not in planned}
    after = {r["id"]: r for r in result["rows"] if r["id"] not in planned}
    if before != after or result["header"] != inventory["header"]:
        raise SystemExit("a row or header outside the planned rows changed")
    return result


def files() -> list[str]:
    tests = [t for e in data.ROWS.values() for t in e.get("tests") or ()]
    tests += data.HEROIC_INSPIRATION["tests"]
    return sorted({t.partition("::")[0] for t in tests})


def collect(paths: Iterable[str] | None = None) -> set[str]:
    done = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "--collect-only",
            "-q",
            "--no-cov",
            "-p",
            "no:cacheprovider",
            *(files() if paths is None else paths),
        ],
        cwd=REPO,
        env={
            **os.environ,
            "PYTHONPATH": os.pathsep.join([str(REPO / "src"), str(REPO)]),
        },
        capture_output=True,
        text=True,
    )
    nodes = {line.strip() for line in done.stdout.splitlines() if "::" in line}
    if done.returncode != 0 or not nodes:
        raise SystemExit(
            f"collection failed:\n{done.stdout[-2000:]}{done.stderr[-2000:]}"
        )
    return nodes


def status_markdown() -> str:
    """``STATUS.md``: one line per row, from the same table as the links."""
    counts = Counter(e["status"] for e in data.ROWS.values())
    out = [
        "# Row-by-row status: the 71 M1 creation/advancement rows",
        "",
        "Generated by `refresh.py --status` from `rows.py`; do not edit by hand.",
        f"Counts: {dict(sorted(counts.items()))}. Only `linked` and `partial` "
        "rows gain a proof (pending, never credited).",
        "",
        "| Row | Status | Covers | Tests | Open / reason |",
        "| --- | --- | --- | --- | --- |",
    ]
    for ident, e in sorted(data.ROWS.items()):
        out.append(
            f"| `{ident}` | {e['status']} | {e['covers']} | "
            f"{len(e.get('tests') or ())} | {e['residual']} |"
        )
    return "\n".join(out) + "\n"


def main(mode: str) -> None:
    if mode == "--status":
        (HERE / "STATUS.md").write_text(
            status_markdown(), encoding="utf-8", newline="\n"
        )
        print("wrote", HERE / "STATUS.md")
        return
    path = inv.INVENTORY_PATH
    read = path.read_bytes()
    inventory = json.loads(read)
    collected = collect()
    planned = plan(inventory, collected) | plan_heroic_inspiration(inventory, collected)
    result = apply(inventory, planned)
    text = inv.serialize_inventory(result)
    # Only this tool's links; the Heroic Inspiration row's earlier tests are carried.
    tests = sorted(
        {t for e in data.ROWS.values() for t in e["tests"]}
        | set(data.HEROIC_INSPIRATION["tests"])
    )
    print("linked rows", len(planned) - 1, "of", len(data.ROWS), "+ Heroic Inspiration")
    print("distinct linked IDs", len(tests), "of", len(collected), "collected")
    if mode == "--collect":
        print("all linked IDs collect; wrote nothing")
        return
    checked = json.loads(text)
    evidence = dict.fromkeys(inv.proof_tests(checked), inv.Evidence.PASSED)
    report = inv.check(
        checked,
        inv.generate_membership(),
        inv.load_approvals(),
        evidence=evidence,
        baseline=inv.load_baseline("HEAD"),
    )
    for line in report.errors:
        print("ERROR", line)
    if not report.ok:
        raise SystemExit("srd_inventory.check is not ok")
    pending = planned.keys() & report.pending.keys()
    print("pending (linked, not credited)", len(pending))
    if len(pending) != len(planned):
        raise SystemExit("a planned row's proof is not reported pending")
    if mode == "--dry":
        print("structure only (every linked ID assumed passed); wrote nothing")
        return
    if path.read_bytes() != read:
        raise SystemExit(f"{path} changed during the run")
    path.write_text(text, encoding="utf-8", newline="\n")
    print("wrote", path)


if __name__ == "__main__":
    args = sys.argv[1:] or ["--collect"]
    if args not in (["--collect"], ["--dry"], ["--status"], ["--write"]):
        raise SystemExit("usage: refresh.py [--collect | --dry | --status | --write]")
    main(args[0])
