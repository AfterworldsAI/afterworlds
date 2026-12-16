"""The C24 inventory migration (CRD Issue 15d, #231 M1) and its check, as one
run: the accepted C23 inventory (``9f4438ed``) to the recorded C24.

    venv/Scripts/python.exe review-15d-m1/m1-combat-contributors/inventory/migrate.py \
        [--collect | --dry] BASE

``BASE`` is the accepted C23 inventory's revision (``9f4438ed``: 85
``guarded_refusal``, 121 rows with proof). The C23 tool
(``../../m1-contributors/inventory/``) and the C21 tool are read, never
changed: the C23 AC1 sentence, release label and per-file tracer; the C21
header check, injection tracer, declared negatives and collect preflight.

1. **Regenerate** the selected release's membership into the file on disk
   (``inv.merge``). Its header must name the recorded C24 (``d.EXPECTED_HEADER``).
2. **Carry** every proved C23 row. Each AC1 sentence a note holds is replaced
   by the same key's sentence from the working catalogue (the old sentence,
   regenerated from the C23 catalogue at ``BASE``, must occur exactly once);
   then the C23 label becomes C24's, and only the reviewed ``NOTE_EDITS``
   change the rest. Linked IDs change only through ``RENAMED``, ``DROPPED``,
   ``ADDED`` and the AC1 IDs of the row's keys (new controls included).
3. **Credit, link.** ``NEW`` rows move ``open`` -> ``guarded_refusal``;
   ``PARTIAL`` rows stay ``open`` with proof. Refused: an AC1 key in no group
   or two; a credit its own cases do not support; a moved digest without its
   exact reviewed pin; injected evidence not declared a negative; a row on
   negatives alone; a priority finding unaccounted for.
4. **Evidence, once** (``inv.run_evidence``), then ``inv.check`` against the
   baseline, the expected disposition changes, and the stale control.
5. **Write** the exact text checked, only if the file did not change meanwhile.

``--collect`` stops after step 3 and reports linked IDs that do not collect.
``--dry`` runs step 4 with every linked ID assumed passed and writes nothing:
structure only, never evidence.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
C23 = HERE.parents[1] / "m1-contributors/inventory"
C21 = HERE.parents[1] / "recording-c21/inventory"
SRC = HERE.parents[2] / "src"
sys.path[:0] = [str(HERE), str(C23), str(C21), str(SRC), str(HERE.parents[2])]

import c21_dispositions as c21  # noqa: E402
import c24_dispositions as d  # noqa: E402

import afterworlds  # noqa: E402
from afterworlds.pipeline.rpg import srd_inventory as inv  # noqa: E402


def _c23_migrate() -> Any:
    """The C23 migration module (read only): its AC1 sentence, release label
    and per-file tracer."""
    spec = importlib.util.spec_from_file_location("c23_migrate", C23 / "migrate.py")
    assert spec and spec.loader  # noqa: S101 — a fixed, committed path
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


m23 = _c23_migrate()
ac1_sentence, release_label, injected = (
    m23.ac1_sentence,
    m23.release_label,
    m23.injected,
)
AC1_JSON = "tests/pipeline/rpg/ac1_contributors.json"


def refuse(why: str) -> None:
    raise SystemExit(f"refused: {why}")


# -- AC1 ---------------------------------------------------------------------


def _expects(row: Mapping[str, Any], role: str) -> set[str]:
    return {c["expect"] for c in row.get("cases", []) if c["role"] == role}


def ac1_plan(rows: Mapping[str, Mapping[str, Any]], guarded_targets: set[str]) -> None:
    """Refuse unless every AC1 key is in exactly one group and its cases
    support the group: a credit, an addition to a guarded row, or a carried
    key whose row is guarded must be credit-shaped (no applicable case silent,
    one executed or refused naming it); a partial or a carried key on an open
    row may be masked but never silent; an open reason must match."""
    carried = d.carried_keys()
    groups = (carried, d.AC1_ADDED, d.AC1_CREDIT, d.AC1_PARTIAL, d.AC1_OPEN)
    named = [k for g in groups for k in g]
    if twice := sorted(k for k, n in Counter(named).items() if n > 1):
        refuse(f"AC1 keys in more than one group: {twice}")
    if missing := sorted(rows.keys() - set(named)):
        refuse(f"AC1 keys with no disposition: {missing}")
    if stale := sorted(set(named) - rows.keys()):
        refuse(f"AC1 keys that no longer exist: {stale}")
    linked = {**carried, **d.AC1_ADDED, **d.AC1_CREDIT, **d.AC1_PARTIAL}
    for key, target in linked.items():
        app = _expects(rows[key], "applicable")
        if not app or "silent" in app:
            refuse(f"AC1 {key} has an omission or no applicable case")
        credit = key in d.AC1_CREDIT or target in guarded_targets
        if credit and not app & {"executed", "refused_naming"}:
            refuse(f"AC1 {key} is refused only through another contributor")
    for key, why in d.AC1_OPEN.items():
        app = _expects(rows[key], "applicable")
        if why.startswith("an omission") and "silent" not in app:
            refuse(f"AC1 {key} is called an omission but no case is silent")
        if why.startswith("AC1 reviews it with no case") and rows[key].get("cases"):
            refuse(f"AC1 {key} has cases")
        if why.startswith("an over-hold") and (app or not rows[key].get("cases")):
            refuse(f"AC1 {key} is called an over-hold but has an applicable case")


# -- the migration -----------------------------------------------------------


def _own(
    own: Mapping[str, tuple[str, list[str]]],
    ac: Mapping[str, str],
    release: str,
    rows: Mapping[str, Mapping[str, Any]],
) -> dict[str, tuple[str, list[str]]]:
    """Each target's sentences (its own, then its AC1 keys') and IDs."""
    out = {i: ([n.format(release=release)], list(ts)) for i, (n, ts) in own.items()}
    for key, target in ac.items():
        notes, tests = out.setdefault(target, ([], []))
        notes.append(ac1_sentence(key, rows[key], release))
        tests.extend(d.ac1(rows, key))
    return {
        i: (" ".join(s for s in n if s), sorted(set(ts))) for i, (n, ts) in out.items()
    }


def plan(
    release: str, rows: Mapping[str, Mapping[str, Any]]
) -> tuple[dict[str, tuple[str, list[str]]], ...]:
    """(added to carried, new, partial)."""
    partial = _own(d.PARTIAL, d.AC1_PARTIAL, release, rows)
    if bad := sorted(i for i, (n, _) in partial.items() if "Open:" not in n):
        refuse(f"partial rows whose note names nothing open: {bad}")
    return (
        _own(d.ADDED, d.AC1_ADDED, release, rows),
        _own(d.NEW, d.AC1_CREDIT, release, rows),
        partial,
    )


def carry_note(
    ident: str,
    note: str,
    old_rows: Mapping[str, Mapping[str, Any]],
    new_rows: Mapping[str, Mapping[str, Any]],
    old: str,
    new: str,
) -> str:
    """*note* on C24: each AC1 sentence regenerated, the label moved, then the
    reviewed edits; nothing else changes."""
    for key in d.keys_of(ident):
        was = ac1_sentence(key, old_rows[key], old)
        if note.count(was) != 1:
            refuse(f"{ident}'s note does not hold AC1 {key}'s C23 sentence once")
        note = note.replace(was, ac1_sentence(key, new_rows[key], new))
    note = note.replace(old, new)
    for was, now, _ in d.NOTE_EDITS.get(ident, []):
        was, now = was.format(release=new), now.format(release=new)
        if note.count(was) != 1:
            refuse(f"{ident}'s note does not hold {was!r} exactly once")
        note = note.replace(was, now)
    return note


def migrate(
    inventory: Mapping[str, Any],
    baseline: Mapping[str, Any],
    old_rows: Mapping[str, Mapping[str, Any]],
    new_rows: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Steps 1-3 on a copy of *inventory*. No test runs here."""
    header = inventory["header"]
    if problems := c21.header_problems(header, d.EXPECTED_HEADER):
        refuse(f"the working header is not the recorded C24: {problems}")
    if problems := c21.header_problems(baseline["header"], d.BASELINE_HEADER):
        refuse(f"the baseline is not the accepted C23 inventory: {problems}")
    base = {r["id"]: r for r in baseline["rows"]}
    proved = {i: r for i, r in base.items() if r.get("proof")}
    guarded = {i for i, r in base.items() if r["disposition"] == d.GUARDED}
    if (len(guarded), len(proved)) != (d.BASELINE_GUARDED, d.BASELINE_PROVED):
        refuse(f"the baseline guards {len(guarded)} and proves {len(proved)} rows")
    ac1_plan(new_rows, guarded)
    release, old = release_label(header), release_label(baseline["header"])
    added, new, partial = plan(release, new_rows)
    if both := new.keys() & partial.keys():
        refuse(f"both credited and partial: {sorted(both)}")
    if again := (new.keys() | partial.keys()) & proved.keys():
        refuse(f"already proved in the baseline: {sorted(again)}")
    if stray := (added.keys() | d.NOTE_EDITS.keys()) - proved.keys():
        refuse(f"edits to rows the baseline does not prove: {sorted(stray)}")
    accounted = proved.keys() | new.keys() | partial.keys()
    if missing := sorted(inv.PRIORITY_FINDINGS.keys() - accounted):
        refuse(f"priority findings with no disposition: {missing}")

    every = {t for r in proved.values() for t in r["proof"]["tests"]}
    if unknown := sorted((d.RENAMED.keys() | d.DROPPED.keys()) - every):
        refuse(f"renamed or dropped IDs no carried row links: {unknown}")
    carried: dict[str, tuple[str, list[str]]] = {}
    for ident, row in proved.items():
        note = carry_note(ident, str(row["note"]), old_rows, new_rows, old, release)
        if old in note or "on the recorded C23" in note:
            refuse(f"{ident}'s note still names C23 as current")
        sentence, more = added.get(ident, ("", []))
        tests = {d.RENAMED.get(t, (t, ""))[0] for t in row["proof"]["tests"]}
        tests = (tests - d.DROPPED.keys()) | set(d.ac1(new_rows, *d.keys_of(ident)))
        carried[ident] = (
            f"{note} {sentence}" if sentence else note,
            sorted(tests | set(more)),
        )
    found = {i: f"priority finding: {f}. " for i, f in inv.PRIORITY_FINDINGS.items()}
    new = {i: (found.get(i, "") + n, ts) for i, (n, ts) in new.items()}
    partial = {i: (found.get(i, "") + n, ts) for i, (n, ts) in partial.items()}

    linked = {
        t for _, ts in (*carried.values(), *new.values(), *partial.values()) for t in ts
    }
    renamed = {t: d.RENAMED.get(t, (t, ""))[0] for t in d.declared_negatives()}
    negatives = {renamed[t] for t in renamed if t not in d.DROPPED}
    traced = injected(linked)
    if undeclared := sorted(traced - negatives):
        refuse(f"injected evidence not declared a negative control: {undeclared}")
    if stale := sorted(negatives - (traced & linked)):
        refuse(f"declared negatives not linked or not injected: {stale}")
    # Mutation controls change a value in memory, which the tracer cannot see:
    # declared by hand, linked, and never also traced (that is a NEGATIVE).
    mutations = set(d.MUTATION_CONTROLS) - d.DROPPED.keys()
    if bad := sorted(mutations - linked | mutations & (traced | negatives)):
        refuse(f"mutation controls not linked, or traced or declared injected: {bad}")
    negatives |= mutations
    for ident, (_, ts) in (carried | new | partial).items():
        if ts and not set(ts) - negatives:
            refuse(f"{ident} is proved by negative controls alone")

    result = copy.deepcopy(dict(inventory))
    rows = {r["id"]: r for r in result["rows"]}
    for ident in carried:
        here, was = rows.get(ident) or {}, proved[ident]
        if any(here.get(k) != was.get(k) for k in ("disposition", "note", "proof")):
            refuse(f"{ident} in the working file differs from the baseline")
    for ident in new | partial:
        if (base.get(ident) or {}).get("disposition") != "open":
            refuse(f"{ident} is not open in the baseline")
        if (rows.get(ident) or {}).get("disposition") != "open":
            refuse(f"{ident} is not open in the working file")
    moved = {
        i: (base[i]["digest"], rows[i]["digest"])
        for i in carried.keys() | new.keys() | partial.keys()
        if base[i]["digest"] != rows[i]["digest"]
    }
    for ident, (was, now) in sorted(moved.items()):
        pin = d.DIGEST_REVIEWED.get(ident)
        if not pin or pin[:2] != (was, now) or not pin[2]:
            refuse(f"{ident}'s digest moved {was} -> {now}: pin it, reviewed")
    if unused := sorted(d.DIGEST_REVIEWED.keys() - moved.keys()):
        refuse(f"digest pins for rows that did not move or carry no proof: {unused}")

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
            **{k: header[k] for k in c21.BINDING},
            **({"override_set_uuid": kept} if ident in carried else {}),
            "digest": row["digest"],
            "tests": tests,
        }
    proven = carried.keys() | new.keys() | partial.keys()
    if stray := [i for i, r in rows.items() if r.get("proof") and i not in proven]:
        refuse(f"proofs outside the carried, credited and partial rows: {stray}")
    return result


def verify(
    result: Mapping[str, Any],
    baseline: Mapping[str, Any],
    membership: inv.Membership,
    evidence: Mapping[str, inv.Evidence],
    expected: set[str],
    partial: set[str],
) -> None:
    failed = {t: o.value for t, o in evidence.items() if o is not inv.Evidence.PASSED}
    print("linked tests", len(evidence), "not passed", len(failed))
    for t, o in sorted(failed.items()):
        print("  ", o, t)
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
    if not report.ok or report.invalidated:
        refuse("inv.check of the migrated inventory is not ok")
    rows = {r["id"]: r for r in result["rows"]}
    before = {r["id"]: r["disposition"] for r in baseline["rows"]}
    changed = {i for i, r in rows.items() if before.get(i) != r["disposition"]}
    guarded = Counter(r["disposition"] for r in rows.values())[d.GUARDED]
    print(
        "changed dispositions",
        len(changed),
        "guarded",
        d.BASELINE_GUARDED,
        "->",
        guarded,
    )
    if changed != expected or guarded != d.BASELINE_GUARDED + len(expected):
        refuse(f"dispositions must change by exactly {sorted(expected)}")
    if bad := sorted(
        i
        for i in partial
        if rows[i]["disposition"] != "open" or not rows[i].get("proof")
    ):
        refuse(f"partial rows must stay open with their proof: {bad}")
    stale = inv.check(
        baseline, membership, approvals, evidence=evidence, baseline=baseline
    )
    print("stale control ok", stale.ok, "errors", len(stale.errors))
    if stale.ok:
        refuse("the baseline inventory passed against the new header")


def _catalogue_at(ref: str) -> dict[str, Any]:
    shown = subprocess.run(
        ["git", "show", f"{ref}:{AC1_JSON}"],
        cwd=HERE.parents[2],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    rows: dict[str, Any] = json.loads(shown.stdout)["rows"]
    return rows


def main(ref: str, mode: str | None) -> None:
    if not Path(afterworlds.__file__).resolve().is_relative_to(SRC):
        refuse(f"afterworlds is imported from {afterworlds.__file__}, not {SRC}")
    path = inv.INVENTORY_PATH
    read = path.read_bytes()
    membership = inv.generate_membership()
    baseline = inv.load_baseline(ref)
    old_rows = _catalogue_at(ref)
    new_rows = json.loads((HERE.parents[2] / AC1_JSON).read_text(encoding="utf-8"))[
        "rows"
    ]
    merged = inv.merge(membership, json.loads(read))
    text = inv.serialize_inventory(migrate(merged, baseline, old_rows, new_rows))
    checked = json.loads(text)
    tests = inv.proof_tests(checked)
    _, new, partial = plan("", new_rows)
    print(
        "header",
        checked["header"]["adapter_version"],
        checked["header"]["manifest_version"],
        "| carried",
        d.BASELINE_PROVED,
        "| new",
        len(new),
        "| partial",
        len(partial),
        "| linked",
        len(tests),
    )
    if mode == "--collect":
        c21_migrate = m23._c21_migrate()
        if missing := c21_migrate.uncollected(tests):
            refuse(f"{len(missing)} linked IDs do not collect: {missing}")
        print("all", len(tests), "linked IDs collect; wrote nothing")
        return
    evidence = (
        dict.fromkeys(tests, inv.Evidence.PASSED)
        if mode == "--dry"
        else inv.run_evidence(tests)
    )
    verify(checked, baseline, membership, evidence, set(new), set(partial))
    if mode == "--dry":
        print("structure only (every linked ID assumed passed); wrote nothing")
        return
    if path.read_bytes() != read:
        refuse(f"{path} changed during the run")
    path.write_text(text, encoding="utf-8", newline="\n")
    print("wrote", path, len(checked["rows"]), "rows")


if __name__ == "__main__":
    args = sys.argv[1:]
    mode = next((a for a in args if a in ("--collect", "--dry")), None)
    refs = [a for a in args if a != mode]
    if len(refs) != 1:
        raise SystemExit("usage: migrate.py [--collect | --dry] BASELINE_REF")
    main(refs[0], mode)
