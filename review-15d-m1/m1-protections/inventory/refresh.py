"""Refresh the C24 inventory for the M1 protections (CRD Issue 15d, #231):
the adapter and manifest moved, the bystander clause executes and falls run
the damage preflight. No disposition changes.

    venv/Scripts/python.exe review-15d-m1/m1-protections/inventory/refresh.py [--dry]

Input is always the inventory at ``BASE`` (``git show``), so a rerun after
peers change tests reproduces the same text. Rules:

1. ``BASE``'s header is the recorded C24 at ``15b-d20-19``; the regenerated
   header differs from it only in ``EXPECTED_HEADER_CHANGE``, and the
   regenerated rows only in ``EXPECTED_GENERATED``.
2. Every proof is rebound to the regenerated adapter and manifest versions.
3. Every linked AC1 sentence, regenerated from the catalogue at ``BASE``,
   occurs once in its row's note and is replaced by the one regenerated from
   the working catalogue (the peer catalogue edits; the release label is
   unchanged).
4. Only the refreshed rows change otherwise: exact reviewed ``NOTE_EDITS``
   (each found once), ``ADDED`` and ``DROPPED`` IDs.
5. The negatives policy of the C24 refresh over every linked ID.
6. Evidence (not ``--dry``): every linked ID of the refreshed rows, and every
   linked ID in a test file changed since ``BASE``, runs once. Every other
   linked ID is carried as passed from ``BASE``'s inventory (the C24 real
   run, ``.claude-pr/c24-scratch/codex-migration.log``); CI runs every link.
7. ``inv.check`` against ``BASE``, then the write, only if the file did not
   change meanwhile.

``--dry`` stops before step 6 and assumes it passed: structure only.
"""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
C24 = HERE.parents[1] / "m1-combat-contributors" / "inventory"
sys.path[:0] = [str(HERE), str(C24)]

import c24_refresh as r24  # noqa: E402
import migrate as m  # noqa: E402
import protections_refresh as p  # noqa: E402

d, c21, inv = m.d, m.c21, m.inv
refuse = m.refuse
REPO = HERE.parents[2]


def _git_show(path: str) -> str:
    return subprocess.run(
        ["git", "show", f"{p.BASE}:{path}"],
        cwd=REPO,
        capture_output=True,
        check=True,
        text=True,
        encoding="utf-8",
    ).stdout


def _changed_test_files() -> set[str]:
    out = subprocess.run(
        ["git", "diff", "--name-only", p.BASE, "--", "tests"],
        cwd=REPO,
        capture_output=True,
        check=True,
        text=True,
    ).stdout
    return {f for f in out.split() if f.endswith(".py")}


def _carried_run_passed() -> None:
    """The carried evidence: the C24 real run reported every linked ID
    passed (its refresh then ran the refreshed rows). Refuse otherwise."""
    log = (REPO / ".claude-pr/c24-scratch/codex-migration.log").read_text("utf-8")
    if "not passed 0" not in log or "wrote " not in log:
        refuse("the C24 migration log does not record a passing, written run")


def _links() -> dict[str, list[str]]:
    by_row: dict[str, list[str]] = {}
    links = {**d.carried_keys(), **d.AC1_ADDED, **d.AC1_CREDIT, **d.AC1_PARTIAL}
    for key, target in links.items():
        by_row.setdefault(target, []).append(key)
    return by_row


def refresh(
    base: Mapping[str, Any],
    membership: Any,
    old_catalogue: Mapping[str, Mapping[str, Any]],
    catalogue: Mapping[str, Mapping[str, Any]],
) -> tuple[dict[str, Any], set[str]]:
    """Steps 1-5 on a copy of *base*; the result and the rows changed."""
    expected_base = {
        **d.EXPECTED_HEADER,
        **{k: old for k, (old, _) in p.EXPECTED_HEADER_CHANGE.items()},
    }
    if problems := c21.header_problems(base["header"], expected_base):
        refuse(f"{p.BASE}'s header is not the recorded C24 at -19: {problems}")
    gen_header = membership.header
    moved = {
        k: (base["header"].get(k), v)
        for k, v in gen_header.items()
        if base["header"].get(k) != v
    }
    if moved != p.EXPECTED_HEADER_CHANGE:
        refuse(f"the header moved {moved}, expected {p.EXPECTED_HEADER_CHANGE}")
    result = copy.deepcopy(dict(base))
    result["header"] = {**gen_header, "retired": base["header"]["retired"]}
    rows = {row["id"]: row for row in result["rows"]}

    generated: dict[str, dict[str, tuple[Any, Any]]] = {}
    for ident, gen in membership.rows.items():
        row = rows[ident]
        for k, v in gen.items():
            if row.get(k) != v:
                generated.setdefault(ident, {})[k] = (row.get(k), v)
                row[k] = v
    if generated != p.EXPECTED_GENERATED:
        refuse(f"generated fields moved {generated}, expected {p.EXPECTED_GENERATED}")

    for row in rows.values():
        if row.get("proof"):
            for k in p.EXPECTED_HEADER_CHANGE:
                row["proof"][k] = gen_header[k]

    release = m.release_label(result["header"])
    if release != m.release_label(base["header"]):
        refuse("the release label moved: this refresh is not a recording")
    changed_ac1: set[str] = set()
    for ident, keys in _links().items():
        for key in keys:
            was = m.ac1_sentence(key, old_catalogue[key], release)
            now = m.ac1_sentence(key, catalogue[key], release)
            if rows[ident]["note"].count(was) != 1:
                refuse(f"{ident}'s note does not hold AC1 {key}'s {p.BASE} sentence")
            if was != now:
                rows[ident]["note"] = rows[ident]["note"].replace(was, now)
                changed_ac1.add(ident)

    proved = {i for i, row in rows.items() if row.get("proof")}
    targets = p.NOTE_EDITS.keys() | p.ADDED.keys()
    if stray := sorted(targets - proved):
        refuse(f"refresh of rows that carry no proof: {stray}")
    linked_before = {t for i in proved for t in rows[i]["proof"]["tests"]}
    if unknown := sorted(p.DROPPED.keys() - linked_before):
        refuse(f"dropped IDs no row links: {unknown}")
    for ident in sorted(targets):
        row = rows[ident]
        note = str(row["note"])
        for was, now, _ in p.NOTE_EDITS.get(ident, []):
            if note.count(was) != 1:
                refuse(f"{ident}'s note does not hold {was[:60]!r}… exactly once")
            note = note.replace(was, now)
        row["note"] = note
        if again := sorted(set(p.ADDED.get(ident, [])) & set(row["proof"]["tests"])):
            refuse(f"{ident} already links {again}")
        tests = set(row["proof"]["tests"]) - p.DROPPED.keys()
        row["proof"]["tests"] = sorted(tests | set(p.ADDED.get(ident, [])))
    for ident in proved - targets:
        if dropped := set(rows[ident]["proof"]["tests"]) & p.DROPPED.keys():
            refuse(f"{ident} links dropped IDs it is not refreshed for: {dropped}")

    for ident, keys in _links().items():
        note, tests = rows[ident]["note"], set(rows[ident]["proof"]["tests"])
        for key in keys:
            if note.count(m.ac1_sentence(key, catalogue[key], release)) != 1:
                refuse(f"{ident}'s note does not hold AC1 {key}'s sentence once")
        if missing := sorted(set(d.ac1(catalogue, *keys)) - tests):
            refuse(f"{ident} no longer links its AC1 IDs: {missing}")

    linked = {t for i in proved for t in rows[i]["proof"]["tests"]}
    declared = {**d.declared_negatives(), **r24.NEGATIVES, **p.NEGATIVES}
    renamed = {d.RENAMED.get(t, (t, ""))[0] for t in declared}
    gone = d.DROPPED.keys() | r24.DROPPED.keys() | p.DROPPED.keys()
    negatives = renamed - gone
    traced = m.injected(linked)
    if undeclared := sorted(traced - negatives):
        refuse(f"injected evidence not declared a negative control: {undeclared}")
    if stale := sorted(negatives - (traced & linked)):
        refuse(f"declared negatives not linked or not injected: {stale}")
    mutations = set(d.MUTATION_CONTROLS) - gone
    if bad := sorted(mutations - linked | mutations & (traced | negatives)):
        refuse(f"mutation controls not linked, or traced or declared injected: {bad}")
    negatives |= mutations
    for ident in proved:
        if not set(rows[ident]["proof"]["tests"]) - negatives:
            refuse(f"{ident} is proved by negative controls alone")
    # A key with a parameter names one ID; one without names every parameter.
    unlinked = {**r24.UNLINKED, **p.UNLINKED}
    if bad_links := sorted(
        t
        for t in linked
        for u in unlinked
        if (t == u if "[" in u else t.split("[")[0] == u)
    ):
        refuse(f"IDs reviewed as not linkable are linked: {bad_links}")

    before = {row["id"]: row for row in base["rows"]}
    allowed = targets | changed_ac1 | generated.keys()
    for ident, row in rows.items():
        was = copy.deepcopy(before[ident])
        if was.get("proof"):
            for k in p.EXPECTED_HEADER_CHANGE:
                was["proof"][k] = gen_header[k]
        if ident not in allowed and row != was:
            refuse(f"{ident} changed but is not a refresh target")
        if row["disposition"] != before[ident]["disposition"]:
            refuse(f"{ident}'s disposition changed")
    return result, targets | changed_ac1


def main(dry: bool) -> None:
    if not Path(m.afterworlds.__file__).resolve().is_relative_to(m.SRC):
        refuse(f"afterworlds is imported from {m.afterworlds.__file__}")
    path = inv.INVENTORY_PATH
    read = path.read_bytes()
    rel = path.relative_to(REPO).as_posix()
    base = json.loads(_git_show(rel))
    old_catalogue = json.loads(_git_show(m.AC1_JSON))["rows"]
    catalogue = json.loads((REPO / m.AC1_JSON).read_text("utf-8"))["rows"]
    membership = inv.generate_membership()
    result, touched = refresh(base, membership, old_catalogue, catalogue)
    text = inv.serialize_inventory(result)
    checked = json.loads(text)
    tests = inv.proof_tests(checked)
    rows = {row["id"]: row for row in checked["rows"]}
    changed_files = _changed_test_files()
    affected = sorted(
        {t for i in touched for t in rows[i]["proof"]["tests"]}
        | {t for t in tests if t.partition("::")[0] in changed_files}
    )
    print(
        "header",
        checked["header"]["adapter_version"],
        checked["header"]["manifest_version"],
    )
    print("rows touched", sorted(touched))
    print(
        "linked",
        len(tests),
        "| run",
        len(affected),
        "| carried",
        len(tests) - len(affected),
    )
    evidence = dict.fromkeys(tests, inv.Evidence.PASSED)  # carried, see step 6
    if not dry:
        _carried_run_passed()
        ran = inv.run_evidence(affected)
        evidence.update({t: ran.get(t, inv.Evidence.ABSENT) for t in affected})
        failed = {t: o.value for t, o in ran.items() if o is not inv.Evidence.PASSED}
        failed |= {t: "absent" for t in affected if t not in ran}
        print("affected tests", len(affected), "not passed", len(failed))
        for t, o in sorted(failed.items()):
            print("  ", o, t)
        if failed:
            refuse("an affected linked test did not pass")
    report = inv.check(
        checked,
        membership,
        inv.load_approvals(),
        evidence=evidence,
        baseline=inv.load_baseline(p.BASE),
    )
    for line in report.errors:
        print("ERROR", line)
    if not report.ok or report.invalidated:
        refuse(f"inv.check is not ok (invalidated: {report.invalidated})")
    counts = Counter(row["disposition"] for row in checked["rows"])
    print("dispositions", dict(sorted(counts.items())))
    if dry:
        print("structure only (affected tests assumed passed); wrote nothing")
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
