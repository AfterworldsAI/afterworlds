"""The C21 inventory migration and its check, as one run (CRD Issue 15d, #231).

    venv/Scripts/python.exe review-15d-m1/recording-c21/inventory/migrate.py BASE

``BASE`` is the git revision of the accepted baseline inventory: the PR's
base, the same ref CI passes to ``check --baseline``. Its header must be the
recorded C20 with 25 guarded rows. Every step happens in memory, and the
file is written only at the end:

1. **Regenerate.** The selected release's membership is merged into the
   inventory on disk (``inv.merge``).
2. **Carry, credit, partly prove, hold** (``c21_dispositions.py``), after
   its refusals:
   - the working file still holds the baseline's 25 guarded rows unedited;
   - every carried row's digest held (or was re-reviewed);
   - every linked test that injects rule evidence (``INJECTION``, traced
     through helpers and fixtures) is a declared negative control
     (``NEGATIVES``), every declared negative is linked and injected, and no
     credited or partial row rests on negatives alone;
   - no reviewer gap is open.
   A carried proof keeps its own override set and takes the header's other
   binding fields. ``NEW`` rows move from ``open`` with a transition;
   ``PARTIAL`` rows stay ``open`` with linked proof for what executes.
3. **Evidence, once.** ``inv.run_evidence`` runs the union of every exact
   node ID that the result links. It is the real, uncached run, and nothing
   is reused across invocations. Any outcome other than passed refuses.
4. **Check.** All of these must hold:
   - ``inv.check`` of the result against the baseline is ok;
   - the only disposition change is ``NEW``, ``open`` to
     ``guarded_refusal``; the guarded count is 25 + ``len(NEW)``; every
     ``HELD`` row is ``open`` with no proof, every ``PARTIAL`` row ``open``
     with proof;
   - the stale control: the baseline's own inventory fails the same
     ``inv.check`` against the C21 membership (same evidence; its IDs that
     are no longer linked count as absent, which only adds errors).
5. **Write.** Steps 3 and 4 run on the parse of the exact serialized text,
   and that same text is written, only if the file is still byte-identical
   to what step 1 read.

``--collect`` stops after step 2: it reports linked IDs that do not collect
(``pytest --collect-only``), runs no test and writes nothing. It is a
preflight, not evidence.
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

sys.path[:0] = [str(Path(__file__).resolve().parent), "src", "."]

import c21_dispositions as d  # noqa: E402

from afterworlds.pipeline.rpg import srd_inventory as inv  # noqa: E402


def refuse(why: str) -> None:
    raise SystemExit(f"refused: {why}")


def migrate(
    inventory: Mapping[str, Any],
    membership_rows: Mapping[str, Mapping[str, Any]],
    baseline: Mapping[str, Any],
) -> dict[str, Any]:
    """Step 2 on a copy of *inventory*. No test runs here."""
    header = inventory["header"]
    if problems := d.header_problems(header, d.EXPECTED_HEADER):
        refuse(str(problems))
    if problems := d.header_problems(baseline["header"], d.BASELINE_HEADER):
        refuse(f"baseline: {problems}")
    if any(d.PENDING.values()):
        refuse(f"reviewer gaps open: {d.PENDING}")
    groups = (d.NEW.keys(), d.PARTIAL.keys(), d.HELD.keys())
    if both := {i for a in groups for b in groups if a is not b for i in a & b}:
        refuse(f"in more than one of NEW, PARTIAL and HELD: {sorted(both)}")
    base = {r["id"]: r for r in baseline["rows"]}
    guarded = {i: r for i, r in base.items() if r["disposition"] == d.GUARDED}
    if len(guarded) != d.BASELINE_GUARDED:
        refuse(f"the baseline guards {len(guarded)}, not {d.BASELINE_GUARDED}")
    if overlap := guarded.keys() & (d.NEW.keys() | d.PARTIAL.keys() | d.HELD.keys()):
        refuse(f"already guarded at C20: {sorted(overlap)}")
    label = d.release_label(header)
    carried = d.plan(guarded, d.c20_label(), label)

    def fill(rows: dict[str, tuple[str, list[str]]]) -> dict[str, Any]:
        # A priority row keeps its finding first, as the carried C20 rows do.
        found = {
            i: f"priority finding: {f}. " for i, f in inv.PRIORITY_FINDINGS.items()
        }
        return {
            i: (found.get(i, "") + n.format(release=label), sorted(set(ts)))
            for i, (n, ts) in rows.items()
        }

    new, partial = fill(d.NEW), fill(d.PARTIAL)
    linked = {
        t for _, ts in (*carried.values(), *new.values(), *partial.values()) for t in ts
    }
    injected = set(d.unusable_evidence(linked))
    if undeclared := sorted(injected - d.NEGATIVES.keys()):
        refuse(f"injected evidence not declared a negative control: {undeclared}")
    if stale := sorted(d.NEGATIVES.keys() - (injected & linked)):
        refuse(f"declared negatives not linked or not injected: {stale}")
    for ident, (_, ts) in (new | partial).items():
        if not set(ts) - d.NEGATIVES.keys():
            refuse(f"{ident} is proved by negative controls alone")
    result = copy.deepcopy(dict(inventory))
    rows = {r["id"]: r for r in result["rows"]}
    for ident in carried:
        here, was = rows.get(ident) or {}, guarded[ident]
        if any(here.get(k) != was.get(k) for k in ("disposition", "note", "proof")):
            refuse(f"{ident} in the working file differs from the baseline")
        moved = here["digest"] != was["proof"]["digest"]
        if moved and ident not in d.DIGEST_REVIEWED:
            refuse(f"C21 moved {ident}'s digest: review it (DIGEST_REVIEWED)")
    for ident in new | partial:
        if (base.get(ident) or {}).get("disposition") != "open":
            refuse(f"{ident} is not open in the baseline")
        if (rows.get(ident) or {}).get("disposition") != "open":
            refuse(f"{ident} is {(rows.get(ident) or {}).get('disposition')}")
    for ident in new:
        rows[ident]["disposition"] = d.GUARDED
        rows[ident]["transition"] = {
            "from": "open",
            "to": d.GUARDED,
            "reason": d.NEW_REASON,
        }
    for ident, (note, tests) in (carried | new | partial).items():
        row = rows[ident]
        kept = (row.get("proof") or {}).get("override_set_uuid")
        row["note"] = note
        row["proof"] = {
            **{k: header[k] for k in d.BINDING},
            **({"override_set_uuid": kept} if ident in carried else {}),
            "digest": row["digest"],
            "tests": tests,
        }
    proved = carried.keys() | new.keys() | partial.keys()
    if stray := [i for i, r in rows.items() if r.get("proof") and i not in proved]:
        refuse(f"proofs outside the carried, credited and partial rows: {stray}")
    return result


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
    """Step 4: refuses unless every rule holds."""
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
    guarded = Counter(r["disposition"] for r in result["rows"])[d.GUARDED]
    print("changed dispositions", changed, "guarded", d.BASELINE_GUARDED, "->", guarded)
    if changed != expected or guarded != d.BASELINE_GUARDED + len(d.NEW):
        refuse(f"dispositions must change by exactly {expected}")
    rows = {r["id"]: r for r in result["rows"]}
    held = [
        i
        for i in d.HELD
        if (rows.get(i) or {}).get("disposition") != "open" or rows[i].get("proof")
    ]
    if held:
        refuse(f"held rows must stay open with no proof: {held}")
    partial = [
        i
        for i in d.PARTIAL
        if (rows.get(i) or {}).get("disposition") != "open" or not rows[i].get("proof")
    ]
    if partial:
        refuse(f"partial rows must stay open with their proof: {partial}")
    stale = inv.check(
        baseline, membership, approvals, evidence=evidence, baseline=baseline
    )
    print("stale control ok", stale.ok, "errors", len(stale.errors))
    if stale.ok:
        refuse("the baseline inventory passed against the C21 membership")


def main(ref: str, collect: bool = False) -> None:
    path = inv.INVENTORY_PATH
    read = path.read_bytes()
    membership = inv.generate_membership()
    inventory = inv.merge(membership, json.loads(read))
    baseline = inv.load_baseline(ref)
    text = inv.serialize_inventory(migrate(inventory, membership.rows, baseline))
    # What is checked is the parse of the exact text that will be written.
    checked = json.loads(text)
    if collect:
        if missing := uncollected(inv.proof_tests(checked)):
            refuse(f"{len(missing)} linked IDs do not collect: {missing}")
        print("all", len(inv.proof_tests(checked)), "linked IDs collect; wrote nothing")
        return
    verify(checked, baseline, membership, inv.run_evidence(inv.proof_tests(checked)))
    if path.read_bytes() != read:
        refuse(f"{path} changed during the run")
    path.write_text(text, encoding="utf-8", newline="\n")
    print("wrote", path, len(checked["rows"]), "rows")


def uncollected(tests: list[str]) -> list[str]:
    """The preflight: linked IDs that ``pytest --collect-only`` does not
    report. It runs no test; it only saves a long evidence run that would
    end on an absent or renamed ID."""
    files = sorted({t.partition("::")[0] for t in tests})
    out = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "--no-cov", *files],
        capture_output=True,
        text=True,
        check=False,
    )
    # One node ID per line; an ID may hold spaces ("[…-spent Hit Point Dice]").
    return sorted(set(tests) - {line.strip() for line in out.stdout.splitlines()})


if __name__ == "__main__":
    args = sys.argv[1:]
    collect = "--collect" in args
    if collect:
        args.remove("--collect")
    if len(args) != 1:
        raise SystemExit("usage: migrate.py [--collect] BASELINE_REF")
    main(args[0], collect=collect)
