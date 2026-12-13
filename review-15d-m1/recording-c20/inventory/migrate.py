"""The C20 inventory migration and its check, as one run (CRD Issue 15d, #231).

    venv/Scripts/python.exe review-15d-m1/recording-c20/inventory/migrate.py 19483560

The argument is the git revision of the accepted baseline inventory. Every
step happens in memory, and the file is written only at the end:

1. **Regenerate.** The selected release's membership is merged into the
   inventory on disk (``inv.merge``, as ``scripts/srd_inventory.py
   generate`` does).
2. **Move.** The 22 C19-guarded rows and the ``NEW`` rows
   (``dispositions.py``), after its refusals.
3. **Rebind.** Every other proof whose row digest is unchanged takes the
   header's projection, adapter and manifest. This is the logic of the
   historical ``../../recording-c16/inventory/rebind.py``, which this file
   does not run or change.
4. **Evidence, once.** ``inv.run_evidence`` runs the union of every exact
   node ID that the result links. It is the real, uncached run, and nothing
   is reused across invocations. Any outcome other than passed refuses.
5. **Check.** All of these must hold:
   - ``inv.check`` of the result against the baseline is ok (no error, no
     invalidated proof);
   - the only disposition change from the baseline is ``NEW``, ``open`` to
     ``guarded_refusal``, and the guarded count grew by exactly ``len(NEW)``;
   - the stale control holds: the baseline's own inventory fails the same
     ``inv.check`` against the C20 membership. It reuses the same evidence,
     so its old proof IDs that are no longer linked count as absent; that
     only adds to its errors.
6. **Write.** Steps 4 and 5 run on the parse of the exact serialized text,
   and that same text is written. The write happens only if the file is
   still byte-identical to what step 1 read.

CI independently runs ``scripts/srd_inventory.py check --baseline``.
"""

from __future__ import annotations

import copy
import json
import sys
from collections import Counter
from collections.abc import Container, Mapping
from pathlib import Path
from typing import Any

sys.path[:0] = [str(Path(__file__).resolve().parent), "src", "."]

import dispositions as d  # noqa: E402

from afterworlds.pipeline.rpg import srd_inventory as inv  # noqa: E402

#: The fields the historical C16 rebind sets on a proof whose digest held.
REBIND = ("projection_uuid", "adapter_version", "manifest_version")


def refuse(why: str) -> None:
    raise SystemExit(f"refused: {why}")


def migrate(
    inventory: Mapping[str, Any],
    membership_rows: Mapping[str, Mapping[str, Any]],
    baseline: Mapping[str, Any],
) -> dict[str, Any]:
    """Steps 2 and 3 on a copy of *inventory*. No test runs here."""
    header = inventory["header"]
    if problems := d.release_problems(header):
        refuse(str(problems))
    if any(d.PENDING.values()):
        refuse(f"reviewer gaps open: {d.PENDING}")
    c19_rows, c19_label = d.load_c19_rows()
    label = d.release_label(header)
    moved = d.plan(c19_rows, c19_label, label)
    new = {i: (n.format(release=label), sorted(ts)) for i, (n, ts) in d.NEW.items()}
    if fixtures := d.fixture_files(
        t for _, ts in (*moved.values(), *new.values()) for t in ts
    ):
        refuse(f"fixture evidence linked from {fixtures}")
    base = {r["id"]: r for r in baseline["rows"]}
    result = copy.deepcopy(dict(inventory))
    rows = {r["id"]: r for r in result["rows"]}
    for ident in moved:
        for where, row in (("baseline", base.get(ident)), ("here", rows.get(ident))):
            if (row or {}).get("disposition") != d.GUARDED:
                refuse(f"{ident} is not {d.GUARDED} in the {where}")
    for ident in new:
        if ident in c19_rows or (base.get(ident) or {}).get("disposition") != "open":
            refuse(f"{ident} is not open in the baseline")
        if rows[ident]["disposition"] not in ("open", d.GUARDED):
            refuse(f"{ident} is {rows[ident]['disposition']}")
        rows[ident]["disposition"] = d.GUARDED
        rows[ident]["transition"] = {
            "from": "open",
            "to": d.GUARDED,
            "reason": d.NEW_REASON,
        }
    for ident, (note, linked) in (moved | new).items():
        row = rows[ident]
        row["note"] = note
        row["proof"] = {
            **{k: header[k] for k in d.BINDING},
            "digest": row["digest"],
            "tests": linked,
        }
    rebind(rows, membership_rows, header, skip=moved.keys() | new.keys())
    return result


def rebind(
    rows: Mapping[str, dict[str, Any]],
    membership_rows: Mapping[str, Mapping[str, Any]],
    header: Mapping[str, Any],
    skip: Container[str],
) -> list[str]:
    """The C16 rebind in memory: a proof whose digest still equals its row's
    generated digest takes the header's ``REBIND`` fields. A moved digest is
    left alone, for the check to report as invalidated."""
    rebound = []
    for ident, row in rows.items():
        proof = row.get("proof")
        gen = membership_rows.get(ident)
        if (
            ident in skip
            or not proof
            or not gen
            or proof.get("digest") != gen["digest"]
        ):
            continue
        if any(proof.get(k) != header[k] for k in REBIND):
            proof.update({k: header[k] for k in REBIND})
            rebound.append(ident)
    return rebound


def changed_dispositions(
    stale: Mapping[str, Any], current: Mapping[str, Any]
) -> dict[str, tuple[str, str]]:
    before = {r["id"]: r["disposition"] for r in stale["rows"]}
    after = {r["id"]: r["disposition"] for r in current["rows"]}
    return {
        i: (before[i], after[i])
        for i in sorted(before.keys() & after.keys())
        if before[i] != after[i]
    }


def verify(
    result: Mapping[str, Any],
    baseline: Mapping[str, Any],
    membership: inv.Membership,
    evidence: Mapping[str, inv.Evidence],
) -> None:
    """Step 5: refuses unless every rule holds."""
    failed = {t: o.value for t, o in evidence.items() if o is not inv.Evidence.PASSED}
    print("linked tests", len(evidence), "not passed", failed)
    if failed:
        refuse("a linked test did not pass")
    approvals = inv.load_approvals()
    report = inv.check(
        result, membership, approvals, evidence=evidence, baseline=baseline
    )
    for line in report.errors:
        print("ERROR", line)
    for ident in report.invalidated:
        print("INVALIDATED", ident)
    if not report.ok:
        refuse("inv.check of the migrated inventory is not ok")
    changed = changed_dispositions(baseline, result)
    expected = {i: ("open", d.GUARDED) for i in d.NEW}
    guarded = [
        Counter(r["disposition"] for r in inventory["rows"])[d.GUARDED]
        for inventory in (baseline, result)
    ]
    print("changed dispositions", changed, "guarded", guarded[0], "->", guarded[1])
    if changed != expected or guarded[1] != guarded[0] + len(d.NEW):
        refuse(f"dispositions must change by exactly {expected}")
    stale = inv.check(
        baseline, membership, approvals, evidence=evidence, baseline=baseline
    )
    print("stale control ok", stale.ok, "errors", len(stale.errors))
    if stale.ok:
        refuse("the baseline inventory passed against the C20 membership")


def main(ref: str) -> None:
    path = inv.INVENTORY_PATH
    read = path.read_bytes()
    membership = inv.generate_membership()
    inventory = inv.merge(membership, json.loads(read))
    baseline = inv.load_baseline(ref)
    text = inv.serialize_inventory(migrate(inventory, membership.rows, baseline))
    # What is checked is the parse of the exact text that will be written.
    checked = json.loads(text)
    verify(checked, baseline, membership, inv.run_evidence(inv.proof_tests(checked)))
    if path.read_bytes() != read:
        refuse(f"{path} changed during the run")
    path.write_text(text, encoding="utf-8", newline="\n")
    print("wrote", path, len(checked["rows"]), "rows")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: migrate.py BASELINE_REF")
    main(sys.argv[1])
