"""The C23 inventory migration (CRD Issue 15d, #231 M1) and its check, as one
run: the merged C21 straight to the recorded C23. C22 was never written (its
run failed on the six published Trample cases), so its notes and evidence
stay in ``review-15d-m1/recording-c22/`` only.

    venv/Scripts/python.exe review-15d-m1/m1-contributors/inventory/migrate.py \
        [--collect | --dry] BASE

``BASE`` is the accepted baseline inventory's revision: the merged C21
(``ada7b45b``, ``15b-d20-17``, ``15b-manifest-13``, 31 guarded rows). The C21
tooling (``../../recording-c21/inventory/``) is read, never changed: its
injected-evidence trace, its declared negatives, its release label and its
collect preflight.

1. **Regenerate.** The selected release's membership merged into the file on
   disk (``inv.merge``). Its header must name the recorded C23, schema 35
   and ``d.EXPECTED_HEADER``'s adapter; the manifest version is what the
   build generates.
2. **Carry, credit, link.** The 38 proved baseline rows are carried, their
   C21 label relabelled to C23, each proof keeping its own override set. AC1
   rows are partitioned (credit, added, partial, open) and each credit is
   checked against AC1's own cases. ``NEW`` rows move ``open`` ->
   ``guarded_refusal``; ``PARTIAL`` rows stay ``open`` with proof. Refused:
   a moved digest without its exact reviewed pin; injected evidence not
   declared a negative; a row on negatives alone; a priority finding left
   unaccounted for.
3. **Evidence, once.** ``inv.run_evidence`` over every linked node ID.
4. **Check.** ``inv.check`` against the baseline is ok; the only disposition
   changes are ``NEW``; partial rows stay open with proof; the baseline's own
   file fails against the new header (the stale control).
5. **Write** the exact text checked, only if the file did not change meanwhile.

``--collect`` stops after step 2 and reports linked IDs that do not collect.
``--dry`` runs step 4 with every linked ID assumed passed and writes nothing:
structure only, never evidence.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
C21 = HERE.parents[1] / "recording-c21/inventory"
sys.path[:0] = [str(HERE), str(C21), "src", "."]

import c21_dispositions as c21  # noqa: E402
import m1_dispositions as d  # noqa: E402

from afterworlds.pipeline.rpg import srd_inventory as inv  # noqa: E402

AC1_JSON = Path("tests/pipeline/rpg/ac1_contributors.json")


def refuse(why: str) -> None:
    raise SystemExit(f"refused: {why}")


def release_label(header: Mapping[str, str]) -> str:
    """The selected recording, in the form the C20 and C21 notes used."""
    sha = header["oracle_sha256"].removeprefix("sha256:")
    name = header["oracle_file"].removesuffix(".json").rsplit("-", 1)[1]
    schema = header["representation_schema"].rsplit("-", 1)[1]
    return (
        f"the recorded {name.upper()} (sha256 {sha[:8]}…, projection "
        f"{header['projection_uuid'][:8]}-…, schema {schema}; "
        f"review-15d-m1/recording-{name}/)"
    )


def injected(tests: set[str]) -> set[str]:
    """C21's tracer, one file per call. Its shared cache reads a file inside
    an import cycle as clean (``test_bounded_checks`` <-> ``test_certification``),
    so one call over many files depends on hash-seeded set order; a fresh
    trace starting at each test's own file does not, and the cache only
    under-reports, so the union loses nothing."""
    files: dict[str, list[str]] = {}
    for t in tests:
        files.setdefault(t.partition("::")[0], []).append(t)
    return {t for ts in files.values() for t in c21.unusable_evidence(ts)}


def _c21_migrate() -> Any:
    """C21's migration module, for its collect preflight (read only)."""
    spec = importlib.util.spec_from_file_location("c21_migrate", C21 / "migrate.py")
    assert spec and spec.loader  # noqa: S101 — a fixed, committed path
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# -- AC1 ---------------------------------------------------------------------


def _ina(cases: list[Mapping[str, Any]]) -> str:
    got = {c["expect"] for c in cases if c["role"] == "inapplicable"}
    if not got:
        return "no inapplicable case pairs it (refused holder-wide)"
    out = []
    if "silent" in got:
        out.append("an inapplicable case plays")
    if "refused_naming" in got:
        out.append("an inapplicable case also refuses (an accepted over-refusal)")
    if "refused_other" in got:
        masks = sorted(
            {
                str(c.get("masked_by"))
                for c in cases
                if c["role"] == "inapplicable" and c["expect"] == "refused_other"
            }
        )
        out.append(f"an inapplicable case refuses through {', '.join(masks)}")
    return "; ".join(out)


def ac1_sentence(key: str, row: Mapping[str, Any], release: str) -> str:
    """What AC1's reviewed cases say of *row*, in one sentence."""
    cases = row["cases"]
    app = [c for c in cases if c["role"] == "applicable"]
    said = []
    if any(c["expect"] == "executed" for c in app):
        said.append("executed")
    if any(c["expect"] == "refused_naming" for c in app):
        said.append("refused before any die, naming it")
    masks = sorted({str(c["masked_by"]) for c in app if c["expect"] == "refused_other"})
    if masks:
        said.append(f"refused before any die through {', '.join(masks)}")
    text = (
        f"AC1 {key} ({row['source']}) on {release}: applicable cases "
        f"{'; '.join(said)}; {_ina(cases)}."
    )
    finding = str(row.get("finding") or "").strip()
    return f"{text} AC1 finding: {finding}" if finding else text


def ac1_plan(rows: Mapping[str, Mapping[str, Any]], open_targets: set[str]) -> None:
    """Refuse unless every AC1 row is in exactly one group, each credit is
    credit-shaped by its own cases, and each open reason matches them. A row
    added to a carried open row (*open_targets*) may be masked only."""
    groups = (d.AC1_CREDIT, d.AC1_ADDED, d.AC1_PARTIAL, d.AC1_OPEN)
    named = [k for g in groups for k in g]
    if twice := sorted(k for k, n in Counter(named).items() if n > 1):
        refuse(f"AC1 rows in more than one group: {twice}")
    if missing := sorted(rows.keys() - set(named)):
        refuse(f"AC1 rows with no disposition: {missing}")
    if stale := sorted(set(named) - rows.keys()):
        refuse(f"AC1 rows that no longer exist: {stale}")
    for key in (*d.AC1_CREDIT, *d.AC1_ADDED, *d.AC1_PARTIAL):
        app = [c["expect"] for c in rows[key]["cases"] if c["role"] == "applicable"]
        if not app or "silent" in app:
            refuse(f"AC1 {key} has an omission or no applicable case")
    guarding = [k for k, t in d.AC1_ADDED.items() if t not in open_targets]
    for key in (*d.AC1_CREDIT, *guarding):
        app = {c["expect"] for c in rows[key]["cases"] if c["role"] == "applicable"}
        if not app & {"executed", "refused_naming"}:
            refuse(f"AC1 {key} is refused only through another contributor")
    for key, why in d.AC1_OPEN.items():
        app = {
            c["expect"] for c in rows[key].get("cases", []) if c["role"] == "applicable"
        }
        if why.startswith("an omission") and "silent" not in app:
            refuse(f"AC1 {key} is called an omission but no case is silent")
        if why.startswith("AC1 reviews it with no case") and rows[key].get("cases"):
            refuse(f"AC1 {key} has cases")


# -- the migration -----------------------------------------------------------


def _plan(release: str, rows: Mapping[str, Mapping[str, Any]]) -> tuple[
    dict[str, tuple[str, list[str]]],
    dict[str, tuple[str, list[str]]],
    dict[str, tuple[str, list[str]]],
]:
    """(added to carried, new, partial): each target's sentences and IDs."""

    def merged(
        own: Mapping[str, tuple[str, list[str]]], ac: Mapping[str, str]
    ) -> dict[str, tuple[str, list[str]]]:
        out = {i: ([n.format(release=release)], list(ts)) for i, (n, ts) in own.items()}
        for key, target in ac.items():
            notes, tests = out.setdefault(target, ([], []))
            notes.append(ac1_sentence(key, rows[key], release))
            tests.extend(d.ac1(key))
        return {i: (" ".join(n), sorted(set(ts))) for i, (n, ts) in out.items()}

    partial = merged(d.PARTIAL, d.AC1_PARTIAL)
    for target, (note, ts) in partial.items():
        if "Open:" not in note:
            partial[target] = (
                f"Partial on {release}. {note} Open: no witness isolates it; its "
                "applicable cases are refused only through another contributor.",
                ts,
            )
    return merged(d.ADDED, d.AC1_ADDED), merged(d.NEW, d.AC1_CREDIT), partial


def migrate(
    inventory: Mapping[str, Any],
    baseline: Mapping[str, Any],
    ac1_rows: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Step 2 on a copy of *inventory*. No test runs here."""
    header = inventory["header"]
    if problems := c21.header_problems(header, d.EXPECTED_HEADER):
        refuse(f"the working header is not the recorded C23: {problems}")
    if problems := c21.header_problems(baseline["header"], d.BASELINE_HEADER):
        refuse(f"the baseline is not the merged C21 inventory: {problems}")
    base = {r["id"]: r for r in baseline["rows"]}
    proved = {i: r for i, r in base.items() if r.get("proof")}
    ac1_plan(ac1_rows, {i for i, r in proved.items() if r["disposition"] == "open"})
    guarded = [i for i, r in base.items() if r["disposition"] == d.GUARDED]
    if (len(guarded), len(proved)) != (d.BASELINE_GUARDED, d.BASELINE_PROVED):
        refuse(f"the baseline guards {len(guarded)} and proves {len(proved)} rows")
    release, old = release_label(header), c21.release_label(baseline["header"])
    added, new, partial = _plan(release, ac1_rows)
    if both := new.keys() & partial.keys():
        refuse(f"both credited and partial: {sorted(both)}")
    if again := (new.keys() | partial.keys()) & proved.keys():
        refuse(f"already proved in the baseline: {sorted(again)}")
    if stray := added.keys() - proved.keys():
        refuse(f"added to rows the baseline does not prove: {sorted(stray)}")
    accounted = proved.keys() | new.keys() | partial.keys()
    if missing := sorted(inv.PRIORITY_FINDINGS.keys() - accounted):
        refuse(f"priority findings with no disposition: {missing}")

    every = {t for r in proved.values() for t in r["proof"]["tests"]}
    if unknown := sorted((d.RENAMED.keys() | d.DROPPED.keys()) - every):
        refuse(f"renamed or dropped IDs no carried row links: {unknown}")
    if stray := d.NOTE_EDITS.keys() - proved.keys():
        refuse(f"note edits on rows the baseline does not prove: {sorted(stray)}")
    carried: dict[str, tuple[str, list[str]]] = {}
    for ident, row in proved.items():
        note = str(row["note"]).replace(old, release)
        for was, now, _ in d.NOTE_EDITS.get(ident, []):
            if note.count(was) != 1:
                refuse(f"{ident}'s note does not hold {was!r} exactly once")
            note = note.replace(was, now)
        sentence, more = added.get(ident, ("", []))
        tests = {
            d.RENAMED[t][0] if t in d.RENAMED else t for t in row["proof"]["tests"]
        }
        carried[ident] = (
            f"{note} {sentence}" if sentence else note,
            sorted((tests - d.DROPPED.keys()) | set(more)),
        )
    found = {i: f"priority finding: {f}. " for i, f in inv.PRIORITY_FINDINGS.items()}
    new = {i: (found.get(i, "") + n, ts) for i, (n, ts) in new.items()}
    partial = {i: (found.get(i, "") + n, ts) for i, (n, ts) in partial.items()}

    linked = {
        t for _, ts in (*carried.values(), *new.values(), *partial.values()) for t in ts
    }
    negatives = {
        **{
            (d.RENAMED[t][0] if t in d.RENAMED else t): v
            for t, v in c21.NEGATIVES.items()
        },
        **d.NEGATIVES,
    }
    traced = injected(linked)
    if undeclared := sorted(traced - negatives.keys()):
        refuse(f"injected evidence not declared a negative control: {undeclared}")
    if stale := sorted(negatives.keys() - (traced & linked)):
        refuse(f"declared negatives not linked or not injected: {stale}")
    for ident, (_, ts) in (new | partial).items():
        if not set(ts) - negatives.keys():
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


def main(ref: str, mode: str | None) -> None:
    path = inv.INVENTORY_PATH
    read = path.read_bytes()
    membership = inv.generate_membership()
    baseline = inv.load_baseline(ref)
    ac1_rows = json.loads(AC1_JSON.read_text(encoding="utf-8"))["rows"]
    merged = inv.merge(membership, json.loads(read))
    text = inv.serialize_inventory(migrate(merged, baseline, ac1_rows))
    checked = json.loads(text)
    tests = inv.proof_tests(checked)
    _, new, partial = _plan("", ac1_rows)
    print(
        "header",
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
        if missing := _c21_migrate().uncollected(tests):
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
