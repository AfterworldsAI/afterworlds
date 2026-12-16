"""Refresh the written C24 inventory's affected notes and links (CRD Issue
15d, #231 M1), under the migration's own rules, with no disposition change.

    venv/Scripts/python.exe review-15d-m1/m1-combat-contributors/inventory/refresh.py \
        [--dry]

1. The written header must be the recorded C24. Only rows ``c24_refresh``
   names change, only on proved rows, and only by exact reviewed ``NOTE_EDITS``
   (each found once), ``ADDED`` and ``DROPPED`` IDs. Every other row stays
   byte-identical, and every disposition is unchanged.
2. Every linked AC1 key's sentence, regenerated from the working catalogue,
   must still occur once in its row's note; its AC1 IDs must still be linked.
3. The negatives policy of ``migrate.py`` over every linked ID: an injected ID
   is a declared negative, a declared negative is linked and injected, a
   mutation control is linked and not traced, and no row rests on negatives.
4. Evidence: every linked ID of the refreshed rows runs once
   (``inv.run_evidence``). Every other linked ID is unchanged from the
   written inventory, whose real run passed it (``codex-migration.log``); it
   is carried as passed, not rerun. CI runs every link.
5. ``inv.check`` against the accepted C23 baseline, then the write, only if
   the file did not change meanwhile.

``--dry`` stops after step 3 and assumes step 4 passed: structure only.
"""

from __future__ import annotations

import copy
import json
import sys
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]

import c24_refresh as r  # noqa: E402
import migrate as m  # noqa: E402

d, c21, inv = m.d, m.c21, m.inv
refuse = m.refuse
RUN_LOG = HERE.parents[2] / ".claude-pr/c24-scratch/codex-migration.log"


def _links() -> dict[str, list[str]]:
    by_row: dict[str, list[str]] = {}
    links = {**d.carried_keys(), **d.AC1_ADDED, **d.AC1_CREDIT, **d.AC1_PARTIAL}
    for key, target in links.items():
        by_row.setdefault(target, []).append(key)
    return by_row


def refresh(
    written: Mapping[str, Any], catalogue: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    """Steps 1-3 on a copy of *written*. No test runs here."""
    if problems := c21.header_problems(written["header"], d.EXPECTED_HEADER):
        refuse(f"the written header is not the recorded C24: {problems}")
    result = copy.deepcopy(dict(written))
    rows = {row["id"]: row for row in result["rows"]}
    proved = {i for i, row in rows.items() if row.get("proof")}
    targets = r.NOTE_EDITS.keys() | r.ADDED.keys()
    if stray := sorted(targets - proved):
        refuse(f"refresh of rows that carry no proof: {stray}")
    linked_before = {t for i in proved for t in rows[i]["proof"]["tests"]}
    if unknown := sorted(r.DROPPED.keys() - linked_before):
        refuse(f"dropped IDs no row links: {unknown}")
    for ident in sorted(targets):
        row = rows[ident]
        note = str(row["note"])
        for was, now, _ in r.NOTE_EDITS.get(ident, []):
            if note.count(was) != 1:
                refuse(f"{ident}'s note does not hold {was[:60]!r}… exactly once")
            note = note.replace(was, now)
        tests = set(row["proof"]["tests"]) - r.DROPPED.keys()
        row["note"] = note
        row["proof"]["tests"] = sorted(tests | set(r.ADDED.get(ident, [])))

    release = m.release_label(result["header"])
    for ident, keys in _links().items():
        note, tests = rows[ident]["note"], set(rows[ident]["proof"]["tests"])
        for key in keys:
            if note.count(m.ac1_sentence(key, catalogue[key], release)) != 1:
                refuse(f"{ident}'s note does not hold AC1 {key}'s sentence once")
        if missing := sorted(set(d.ac1(catalogue, *keys)) - tests):
            refuse(f"{ident} no longer links its AC1 IDs: {missing}")

    linked = {t for i in proved for t in rows[i]["proof"]["tests"]}
    declared = {**d.declared_negatives(), **r.NEGATIVES}
    renamed = {d.RENAMED.get(t, (t, ""))[0] for t in declared}
    negatives = renamed - d.DROPPED.keys() - r.DROPPED.keys()
    traced = m.injected(linked)
    if undeclared := sorted(traced - negatives):
        refuse(f"injected evidence not declared a negative control: {undeclared}")
    if stale := sorted(negatives - (traced & linked)):
        refuse(f"declared negatives not linked or not injected: {stale}")
    mutations = set(d.MUTATION_CONTROLS) - d.DROPPED.keys()
    if bad := sorted(mutations - linked | mutations & (traced | negatives)):
        refuse(f"mutation controls not linked, or traced or declared injected: {bad}")
    negatives |= mutations
    for ident in proved:
        if not set(rows[ident]["proof"]["tests"]) - negatives:
            refuse(f"{ident} is proved by negative controls alone")
    if unlinked := sorted(
        t for t in linked for u in r.UNLINKED if t.split("[")[0] == u
    ):
        refuse(f"IDs reviewed as not linkable are linked: {unlinked}")

    before = {row["id"]: row for row in written["rows"]}
    for ident, row in rows.items():
        if ident not in targets and row != before[ident]:
            refuse(f"{ident} changed but is not a refresh target")
        if row["disposition"] != before[ident]["disposition"]:
            refuse(f"{ident}'s disposition changed")
    return result


def _real_run_passed() -> None:
    """The written inventory's evidence: its real run reported every linked ID
    passed. Refuse to carry it otherwise."""
    log = RUN_LOG.read_text(encoding="utf-8")
    if "not passed 0" not in log or "wrote " not in log:
        refuse(f"{RUN_LOG} does not record a passing, written real run")


def main(dry: bool) -> None:
    if not Path(m.afterworlds.__file__).resolve().is_relative_to(m.SRC):
        refuse(f"afterworlds is imported from {m.afterworlds.__file__}")
    path = inv.INVENTORY_PATH
    read = path.read_bytes()
    written = json.loads(read)
    catalogue = json.loads((m.HERE.parents[2] / m.AC1_JSON).read_text("utf-8"))
    result = refresh(written, catalogue["rows"])
    text = inv.serialize_inventory(result)
    checked = json.loads(text)
    tests = inv.proof_tests(checked)
    targets = sorted(r.NOTE_EDITS.keys() | r.ADDED.keys())
    rows = {row["id"]: row for row in checked["rows"]}
    affected = sorted({t for i in targets for t in rows[i]["proof"]["tests"]})
    print("targets", len(targets), "| linked", len(tests), "| run", len(affected))
    if dry:
        evidence = dict.fromkeys(tests, inv.Evidence.PASSED)
    else:
        _real_run_passed()
        evidence = dict.fromkeys(tests, inv.Evidence.PASSED)  # carried, see step 4
        ran = inv.run_evidence(affected)
        evidence.update({t: ran.get(t, inv.Evidence.ABSENT) for t in affected})
        failed = {t: o.value for t, o in ran.items() if o is not inv.Evidence.PASSED}
        failed |= {t: "absent" for t in affected if t not in ran}
        print("refreshed rows' tests", len(affected), "not passed", len(failed))
        for t, o in sorted(failed.items()):
            print("  ", o, t)
        if failed:
            refuse("a refreshed row's linked test did not pass")
    report = inv.check(
        checked,
        inv.generate_membership(),
        inv.load_approvals(),
        evidence=evidence,
        baseline=inv.load_baseline(d.BASELINE_REF),
    )
    for line in report.errors:
        print("ERROR", line)
    if not report.ok or report.invalidated:
        refuse("inv.check of the refreshed inventory is not ok")
    counts = Counter(row["disposition"] for row in checked["rows"])
    print("dispositions", dict(sorted(counts.items())))
    if dry:
        print("structure only (refreshed tests assumed passed); wrote nothing")
        return
    if path.read_bytes() != read:
        refuse(f"{path} changed during the run")
    path.write_text(text, encoding="utf-8", newline="\n")
    print("wrote", path, len(checked["rows"]), "rows")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args not in ([], ["--dry"]):
        raise SystemExit("usage: refresh.py [--dry]")
    main(args == ["--dry"])
