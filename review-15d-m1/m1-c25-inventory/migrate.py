"""Migrate the inventory to the recorded C25 (CRD Issue 15d, #231 M1): the
release moves, six components' generated fields move, two rows are proved
for the first time, the C25 witnesses are linked and the stale C24 refusal
witnesses dropped.

    venv/Scripts/python.exe review-15d-m1/m1-c25-inventory/migrate.py \
        [--dry | --collect]

Input is always the inventory and AC1 catalogue at ``BASE`` (``git show``),
so a rerun after peers change tests reproduces the same text. Data and the
reasons: ``c25_dispositions.py``. Rules:

1. ``BASE`` holds ``BASE_COUNTS``. The regenerated header differs from it in
   ``HEADER_CHANGE`` exactly (exclusions and the override set unchanged); the
   identities are BASE's; generated fields move on ``GENERATED_MOVED`` rows
   only, each to its pinned digest. Every proof is rebound to the header and
   a moved row's proof to its new digest.
2. Every AC1 key is linked or carries an unlinked reason (the refresh's
   groups). Each linked key's sentence at ``BASE`` (BASE's catalogue, C24
   label) occurs once in its row's note and becomes the working catalogue's
   under the C25 label; then the C24 label becomes C25's everywhere, and no
   proved note may still name C24's.
3. Only reviewed changes otherwise: ``NOTE_EDITS`` (each found once),
   ``APPENDS``, ``ADDED``/``DROPPED`` IDs, ``MINTED`` notes and proofs (rows
   open and unproved at BASE), ``TRANSITIONS`` (``open`` ->
   ``guarded_refusal``, AC1 keys credit-shaped) and ``PARTIAL`` (stay open).
   A new AC1 control's IDs are derived for every row of its keys.
4. Negatives (the earlier refreshes' policy): injected evidence must be a
   declared negative, a declared negative must be linked and injected, no
   row rests on negatives alone, nothing ``UNLINKED`` is linked.
5. Evidence (not ``--dry``): every linked ID runs once. ``inv.check`` against
   ``BASE``; the ``BASE`` inventory must fail against the new header; the
   dispositions change by ``TRANSITIONS`` exactly; the write, only if the
   file did not change meanwhile.

``--dry`` runs 1-4 and the checks of 5 with every linked ID assumed passed
and writes nothing: structure only, never evidence. ``--collect`` reports
linked IDs ``pytest --collect-only`` does not collect, and writes nothing.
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
PLAYTEST = HERE.parents[0] / "m1-playtest-inventory"
PROTECTIONS = HERE.parents[0] / "m1-protections" / "inventory"
C24 = HERE.parents[0] / "m1-combat-contributors" / "inventory"
# This file is ``migrate.py`` too: off the path, so ``import migrate`` (here
# and in the playtest refresh) is the C24 migration, never this script.
sys.path[:] = [x for x in sys.path if Path(x or ".").resolve() != HERE]
sys.path[:0] = [str(PLAYTEST), str(PROTECTIONS), str(C24)]

import c24_refresh as r24  # noqa: E402
import migrate as m  # noqa: E402  (the C24 migration: label, AC1 sentence, tracer)
import playtest_refresh as p  # noqa: E402
import protections_refresh as r25  # noqa: E402


def _load(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader  # noqa: S101 - a fixed, committed path
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# The playtest refresh (AC1 links and groups), by path: several tools are
# named refresh.py.
r = _load("playtest_refresh_tool", PLAYTEST / "refresh.py")
sys.path.insert(0, str(HERE))
import c25_dispositions as c  # noqa: E402

d, inv = m.d, m.inv
refuse = m.refuse
REPO = HERE.parents[1]
GUARDED = "guarded_refusal"


def _git_show(path: str) -> str:
    return subprocess.run(
        ["git", "show", f"{c.BASE}:{path}"],
        cwd=REPO,
        capture_output=True,
        check=True,
        text=True,
        encoding="utf-8",
    ).stdout


def ac1_ids(catalogue: Mapping[str, Mapping[str, Any]], *keys: str) -> set[str]:
    return r.ac1_ids(catalogue, *keys) | {
        d.A1 + t for t, named in c.AC1_CONTROLS_NEW.items() if set(named) & set(keys)
    }


def _header(base: Mapping[str, Any], gen: Mapping[str, Any]) -> dict[str, Any]:
    if base["header"]["exclusions"] != gen["exclusions"]:
        refuse("the exclusions moved")
    moved = {
        k: (base["header"].get(k), v)
        for k, v in gen.items()
        if base["header"].get(k) != v and k != "exclusions"
    }
    if moved != c.HEADER_CHANGE:
        refuse(f"the header moved {moved}, expected {c.HEADER_CHANGE}")
    return {**gen, "retired": base["header"]["retired"]}


def migrate(
    base: Mapping[str, Any],
    membership: Any,
    old_catalogue: Mapping[str, Mapping[str, Any]],
    catalogue: Mapping[str, Mapping[str, Any]],
) -> tuple[dict[str, Any], set[str]]:
    """Steps 1-4 on a copy of *base*; the result and the rows changed beyond
    the rebinding and the label."""
    counts = (
        len(base["rows"]),
        len(inv.proof_tests(base)),
        sum(row["disposition"] == GUARDED for row in base["rows"]),
    )
    if counts != c.BASE_COUNTS:
        refuse(f"{c.BASE} holds {counts}, expected {c.BASE_COUNTS}")
    result = copy.deepcopy(dict(base))
    header = result["header"] = _header(base, membership.header)
    rows = {row["id"]: row for row in result["rows"]}
    if rows.keys() != membership.rows.keys():
        refuse("the generated identities differ from BASE's")
    moved = set()
    for ident, gen in membership.rows.items():
        if [k for k, v in gen.items() if rows[ident].get(k) != v]:
            moved.add(ident)
            pin = c.GENERATED_MOVED.get(ident)
            if not pin or pin[:2] != (rows[ident]["digest"], gen["digest"]):
                refuse(f"{ident}: generated fields moved unpinned; review them")
            rows[ident].update(gen)
    if stale := sorted(c.GENERATED_MOVED.keys() - moved):
        refuse(f"pinned rows whose generated fields did not move: {stale}")

    proved = {i for i, row in rows.items() if row.get("proof")}
    for ident in proved:
        proof = rows[ident]["proof"]
        for k in inv._PROOF_BINDING:
            if k in c.HEADER_CHANGE:
                proof[k] = header[k]
            elif proof.get(k) != header[k]:
                refuse(f"{ident}: proof {k} is not the header's")
        if ident in moved:
            proof["digest"] = rows[ident]["digest"]

    r._ac1_groups(catalogue)
    old, new = m.release_label(base["header"]), m.release_label(header)
    if old == new:
        refuse("the release label did not move: this is not a recording")
    links = r.links()
    for key, ident in links.items():
        was = m.ac1_sentence(key, old_catalogue[key], old)
        if rows[ident]["note"].count(was) != 1:
            refuse(f"{ident}'s note does not hold AC1 {key}'s {c.BASE} sentence")
        now = m.ac1_sentence(key, catalogue[key], new)
        rows[ident]["note"] = rows[ident]["note"].replace(was, now)
    for ident in proved:
        rows[ident]["note"] = rows[ident]["note"].replace(old, new)
        if old in rows[ident]["note"]:
            refuse(f"{ident}'s note still names {old}")

    if stray := sorted((c.MINTED.keys() & proved) | (c.MINTED.keys() - rows.keys())):
        refuse(f"minted rows already proved or absent: {stray}")
    for ident in c.MINTED:
        if rows[ident]["disposition"] != "open" or rows[ident].get("note"):
            refuse(f"{ident} is not an open row without a note at {c.BASE}")
        rows[ident]["note"] = c.MINTED[ident].format(release=new)
        rows[ident]["proof"] = {
            **{k: header[k] for k in inv._PROOF_BINDING},
            "override_set_uuid": header["override_set_uuid"],
            "digest": rows[ident]["digest"],
            "tests": [],
        }
    proved |= c.MINTED.keys()
    targets = c.NOTE_EDITS.keys() | c.APPENDS.keys() | c.ADDED.keys()
    if stray := sorted((targets | c.TRANSITIONS.keys() | c.PARTIAL) - proved):
        refuse(f"changes to rows that carry no proof: {stray}")
    if bad := sorted(c.PARTIAL - c.MINTED.keys()):
        refuse(f"partial rows not minted here: {bad}")
    linked_before = {t for i in proved for t in rows[i]["proof"]["tests"]}
    if unknown := sorted(c.DROPPED.keys() - linked_before):
        refuse(f"dropped IDs no row links: {unknown}")
    for ident in proved:
        row = rows[ident]
        note = str(row["note"])
        for was, now, _ in c.NOTE_EDITS.get(ident, []):
            was, now = was.format(release=new), now.format(release=new)
            if note.count(was) != 1:
                refuse(f"{ident}'s note does not hold {was[:60]!r}... exactly once")
            note = note.replace(was, now)
        if ident in c.APPENDS:
            note = f"{note} {c.APPENDS[ident]}"
        row["note"] = note
        added = set(c.ADDED.get(ident, []))
        if again := sorted(added & set(row["proof"]["tests"])):
            refuse(f"{ident} already links {again}")
        row["proof"]["tests"] = sorted(
            (set(row["proof"]["tests"]) - c.DROPPED.keys()) | added
        )

    keys_of: dict[str, list[str]] = {}
    for key, ident in links.items():
        keys_of.setdefault(ident, []).append(key)
    fresh = {k for ks in c.AC1_CONTROLS_NEW.values() for k in ks}
    gained = set()
    for ident, keys in keys_of.items():
        tests = set(rows[ident]["proof"]["tests"])
        if set(keys) & fresh:
            gained.add(ident)
            rows[ident]["proof"]["tests"] = sorted(tests | ac1_ids(catalogue, *keys))
        for key in keys:
            if rows[ident]["note"].count(m.ac1_sentence(key, catalogue[key], new)) != 1:
                refuse(f"{ident}'s note does not hold AC1 {key}'s sentence once")
        if missing := sorted(
            ac1_ids(catalogue, *keys) - set(rows[ident]["proof"]["tests"])
        ):
            refuse(f"{ident} does not link its AC1 IDs: {missing}")

    for ident, reason in c.TRANSITIONS.items():
        row = rows[ident]
        if row["disposition"] != "open":
            refuse(f"{ident} is not open at {c.BASE}")
        for key in keys_of.get(ident, []):
            if not r._applicable(catalogue[key]) & {"executed", "refused_naming"}:
                refuse(f"{ident}: AC1 {key} is refused only through another")
        if "Open" not in row["note"] or "Executed on" not in row["note"]:
            refuse(f"{ident}'s note must say what executes and name what is open")
        row["disposition"] = GUARDED
        row["transition"] = {"from": "open", "to": GUARDED, "reason": reason}
    for ident in c.PARTIAL:
        if "Open:" not in rows[ident]["note"]:
            refuse(f"partial {ident}'s note names nothing open")

    _negatives(rows, proved)
    return result, targets | c.MINTED.keys() | gained


def _negatives(rows: Mapping[str, Any], proved: set[str]) -> None:
    linked = {t for i in proved for t in rows[i]["proof"]["tests"]}
    declared = {
        **d.declared_negatives(),
        **r24.NEGATIVES,
        **r25.NEGATIVES,
        **p.NEGATIVES,
        **c.NEGATIVES,
    }
    gone = (
        d.DROPPED.keys()
        | r24.DROPPED.keys()
        | r25.DROPPED.keys()
        | p.DROPPED.keys()
        | c.DROPPED.keys()
    )
    negatives = {d.RENAMED.get(t, (t, ""))[0] for t in declared} - gone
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
    unlinked = {**r24.UNLINKED, **r25.UNLINKED, **p.UNLINKED, **c.UNLINKED}
    if bad_links := sorted(
        t
        for t in linked
        for u in unlinked
        if (t == u if "[" in u else t.split("[")[0] == u)
    ):
        refuse(f"IDs reviewed as not linkable are linked: {bad_links}")
    for control, key in p.AC1_CONTROLS_UNLINKED.items():
        if key in r.links() or d.A1 + control in linked:
            refuse(f"AC1 control {control} of an unlinked key is linked")


def _unchanged_elsewhere(
    base: Mapping[str, Any], result: Mapping[str, Any], allowed: set[str]
) -> None:
    """Outside *allowed*, a row changes only by its generated fields, the
    proof rebinding and the AC1 sentences and label in its note."""
    before = {row["id"]: row for row in base["rows"]}
    for row in result["rows"]:
        was = before[row["id"]]
        if row["id"] in allowed:
            continue
        keep = ("disposition", "transition", "owner", "milestone")
        if any(row.get(k) != was.get(k) for k in keep):
            refuse(f"{row['id']} changed but is not a migration target")
        if was.get("proof") and set(row["proof"]["tests"]) != set(
            was["proof"]["tests"]
        ):
            refuse(f"{row['id']}'s links changed but it is not a migration target")


def main(mode: str | None) -> None:
    if not Path(m.afterworlds.__file__).resolve().is_relative_to(m.SRC):
        refuse(f"afterworlds is imported from {m.afterworlds.__file__}")
    path = inv.INVENTORY_PATH
    read = path.read_bytes()
    base = json.loads(_git_show(path.relative_to(REPO).as_posix()))
    old_catalogue = json.loads(_git_show(m.AC1_JSON))["rows"]
    catalogue = json.loads((REPO / m.AC1_JSON).read_text("utf-8"))["rows"]
    membership = inv.generate_membership()
    result, touched = migrate(base, membership, old_catalogue, catalogue)
    _unchanged_elsewhere(base, result, touched)
    text = inv.serialize_inventory(result)
    checked = json.loads(text)
    tests = inv.proof_tests(checked)
    print("label", m.release_label(checked["header"]))
    print(
        "header",
        checked["header"]["adapter_version"],
        checked["header"]["manifest_version"],
        checked["header"]["representation_schema"],
    )
    print("rows touched", len(touched))
    for ident in sorted(touched):
        print("  ", ident)
    print(
        "linked",
        len(tests),
        "| dropped",
        len(c.DROPPED),
        "| run",
        0 if mode else len(tests),
    )
    if mode == "--collect":
        if missing := m.m23._c21_migrate().uncollected(tests):
            refuse(f"{len(missing)} linked IDs do not collect: {missing}")
        print("all", len(tests), "linked IDs collect; wrote nothing")
        return
    if mode == "--dry":
        evidence = dict.fromkeys(tests, inv.Evidence.PASSED)
    else:
        evidence = inv.run_evidence(tests)
        failed = {
            t: o.value for t, o in evidence.items() if o is not inv.Evidence.PASSED
        }
        failed |= {t: "absent" for t in tests if t not in evidence}
        print("linked tests", len(tests), "not passed", len(failed))
        for t, o in sorted(failed.items()):
            print("  ", o, t)
        if failed:
            refuse("a linked test did not pass")
    approvals = inv.load_approvals()
    baseline = inv.load_baseline(c.BASE)
    report = inv.check(
        checked, membership, approvals, evidence=evidence, baseline=baseline
    )
    for line in report.errors:
        print("ERROR", line)
    if not report.ok or report.invalidated:
        refuse(f"inv.check is not ok (invalidated: {report.invalidated})")
    stale = inv.check(base, membership, approvals, evidence=evidence, baseline=baseline)
    print("stale control: BASE fails against the new header:", not stale.ok)
    if stale.ok:
        refuse(f"the {c.BASE} inventory passed against the new header")
    before = {row["id"]: row["disposition"] for row in base["rows"]}
    changed = {
        row["id"] for row in checked["rows"] if before[row["id"]] != row["disposition"]
    }
    if changed != c.TRANSITIONS.keys():
        refuse(f"dispositions changed {sorted(changed)}")
    counts = Counter(row["disposition"] for row in checked["rows"])
    print("dispositions", dict(sorted(counts.items())), "rows", len(checked["rows"]))
    if mode == "--dry":
        print("structure only (every linked ID assumed passed); wrote nothing")
        return
    if path.read_bytes() != read:
        refuse(f"{path} changed during the run")
    path.write_text(text, encoding="utf-8", newline="\n")
    print("wrote", path, len(checked["rows"]), "rows")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args not in ([], ["--dry"], ["--collect"]):
        raise SystemExit("usage: migrate.py [--dry | --collect]")
    main(args[0] if args else None)
