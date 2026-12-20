"""Refresh the C25 inventory for M1 integrated play (CRD Issue 15d, #231):
the adapter moved, no generated field or disposition moves, the batch's
witnesses are linked and the note text it made untrue is corrected.

    venv/Scripts/python.exe review-15d-m1/m1-integrated-inventory/refresh.py \
        [--dry | --collect]

Input is always the inventory and AC1 catalogue at ``BASE`` (``git show``),
so a rerun after peers change tests reproduces the same text. Rules (the
playtest refresh's, ``../m1-playtest-inventory/refresh.py``, on the C25
chain of ``../m1-c25-inventory/``):

1. ``BASE`` holds ``BASE_COUNTS``. The regenerated header differs from it in
   ``VERSION_CHANGE`` only; the identities are BASE's and no generated row
   field moves. Every proof is rebound to the new adapter version (the other
   binding keys must already equal the header's). The release label does
   not move.
2. Every AC1 key is linked or carries an unlinked reason. Each linked key's
   sentence at ``BASE`` occurs once in its row's note and is replaced by the
   working catalogue's, and the row links its AC1 IDs.
3. Only reviewed changes otherwise, on proved rows: ``NOTE_EDITS`` (each
   found once), ``APPENDS``, ``ADDED``/``DROPPED`` IDs, and ``MINTED`` proofs
   on rows open and unproved at ``BASE`` (they stay open; the note must name
   what is open). Nothing transitions.
4. Negatives (the earlier refreshes' policy, C25's declarations included):
   injected evidence must be declared, a declared negative must be linked and
   injected, nothing ``UNLINKED`` is linked. ``DIAGNOSTICS`` (guard or mask
   bypasses the tracer cannot see) must be linked and are counted with the
   negatives, so no row rests on negatives and diagnostics alone.
5. Evidence (not ``--dry``): every linked ID runs once. ``inv.check`` against
   ``BASE``; the ``BASE`` inventory must fail against the new header; no
   disposition changes; the write, only if the file did not change meanwhile.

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
REPO = HERE.parents[1]


def _load(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader  # noqa: S101 - a fixed, committed path
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# The C25 migration (by path: it is named migrate.py like the C24 tool it
# imports) gives the chain: C24's label, AC1 sentence and tracer (m), the
# playtest refresh's AC1 links and groups (r), the earlier data and C25's (c).
c25m = _load("c25_migration", HERE.parents[0] / "m1-c25-inventory" / "migrate.py")
sys.path.insert(0, str(HERE))
import integrated_refresh as p  # noqa: E402

m, r, d, c, inv = c25m.m, c25m.r, c25m.d, c25m.c, c25m.inv
refuse = m.refuse
GUARDED = "guarded_refusal"
_earlier_links = r.links


def links() -> dict[str, str]:
    """Every linked AC1 key and its row: the earlier chain's and ours."""
    return {**_earlier_links(), **p.AC1_NEW}


# The playtest refresh's group check reads its module's ``links``.
r.links = links


def ac1_ids(catalogue: Mapping[str, Mapping[str, Any]], *keys: str) -> set[str]:
    return c25m.ac1_ids(catalogue, *keys) | {
        d.A1 + t for t, named in p.AC1_CONTROLS_NEW.items() if set(named) & set(keys)
    }


def _git_show(path: str) -> str:
    return subprocess.run(
        ["git", "show", f"{p.BASE}:{path}"],
        cwd=REPO,
        capture_output=True,
        check=True,
        text=True,
        encoding="utf-8",
    ).stdout


def refresh(
    base: Mapping[str, Any],
    membership: Any,
    old_catalogue: Mapping[str, Mapping[str, Any]],
    catalogue: Mapping[str, Mapping[str, Any]],
) -> tuple[dict[str, Any], set[str]]:
    """Steps 1-4 on a copy of *base*; the result and the rows changed beyond
    the rebinding."""
    rows_in = base["rows"]
    counts = (
        len(rows_in),
        len(inv.proof_tests(base)),
        sum(row["disposition"] == GUARDED for row in rows_in),
    )
    if counts != p.BASE_COUNTS:
        refuse(f"{p.BASE} holds {counts}, expected {p.BASE_COUNTS}")
    gen = membership.header
    if gen["exclusions"] != base["header"]["exclusions"]:
        refuse("the exclusions moved")
    moved = {
        k: (base["header"].get(k), v)
        for k, v in gen.items()
        if base["header"].get(k) != v and k != "exclusions"
    }
    if moved != p.VERSION_CHANGE:
        refuse(f"the header moved {moved}, expected {p.VERSION_CHANGE}")
    result = copy.deepcopy(dict(base))
    header = result["header"] = {**gen, "retired": base["header"]["retired"]}
    rows = {row["id"]: row for row in result["rows"]}
    if rows.keys() != membership.rows.keys():
        refuse("the generated identities differ from BASE's")
    for ident, generated in membership.rows.items():
        if stale := [k for k, v in generated.items() if rows[ident].get(k) != v]:
            refuse(f"{ident}: generated fields moved {stale}; review them first")
    proved = {i for i, row in rows.items() if row.get("proof")}
    for ident in proved:
        proof = rows[ident]["proof"]
        for k in inv._PROOF_BINDING:
            if k in p.VERSION_CHANGE:
                proof[k] = header[k]
            elif proof.get(k) != header[k]:
                refuse(f"{ident}: proof {k} is not the header's")

    r._ac1_groups(catalogue)
    release = m.release_label(header)
    if release != m.release_label(base["header"]):
        refuse("the release label moved: this refresh is not a recording")
    links = r.links()
    if again := sorted(p.AC1_NEW.keys() & old_catalogue.keys()):
        refuse(f"AC1_NEW keys already in {p.BASE}'s catalogue: {again}")
    changed: set[str] = set()
    for key, ident in links.items():
        if key in p.AC1_NEW:
            continue  # appended below, to the row this refresh proves
        was = m.ac1_sentence(key, old_catalogue[key], release)
        now = m.ac1_sentence(key, catalogue[key], release)
        if rows[ident]["note"].count(was) != 1:
            refuse(f"{ident}'s note does not hold AC1 {key}'s {p.BASE} sentence")
        if was != now:
            rows[ident]["note"] = rows[ident]["note"].replace(was, now)
            changed.add(ident)

    for ident, note in p.MINTED.items():
        row = rows.get(ident)
        if not row or row["disposition"] != "open" or ident in proved:
            refuse(f"minted {ident} is not an open, unproved row at {p.BASE}")
        if row.get("note") or "Open:" not in note:
            refuse(f"minted {ident} has a note already, or its note names nothing open")
        row["note"] = note
        row["proof"] = {
            **{k: header[k] for k in inv._PROOF_BINDING},
            "override_set_uuid": header["override_set_uuid"],
            "digest": row["digest"],
            "tests": [],
        }
    proved |= p.MINTED.keys()
    targets = p.NOTE_EDITS.keys() | p.APPENDS.keys() | p.ADDED.keys()
    if stray := sorted(targets - proved):
        refuse(f"refresh of rows that carry no proof: {stray}")
    linked_before = {t for i in proved for t in rows[i]["proof"]["tests"]}
    if unknown := sorted(p.DROPPED.keys() - linked_before):
        refuse(f"dropped IDs no row links: {unknown}")
    for ident in proved:
        row = rows[ident]
        note = str(row["note"])
        for was, now, _ in p.NOTE_EDITS.get(ident, []):
            if note.count(was) != 1:
                refuse(f"{ident}'s note does not hold {was[:60]!r}... exactly once")
            note = note.replace(was, now)
        if ident in p.APPENDS:
            note = f"{note} {p.APPENDS[ident]}"
        for key, target in p.AC1_NEW.items():
            if target == ident:
                note = f"{note} {m.ac1_sentence(key, catalogue[key], release)}"
        row["note"] = note
        added = set(p.ADDED.get(ident, []))
        if again := sorted(added & set(row["proof"]["tests"])):
            refuse(f"{ident} already links {again}")
        if (set(row["proof"]["tests"]) & p.DROPPED.keys()) and ident not in targets:
            refuse(f"{ident} links dropped IDs it is not refreshed for")
        row["proof"]["tests"] = sorted(
            (set(row["proof"]["tests"]) - p.DROPPED.keys()) | added
        )

    keys_of: dict[str, list[str]] = {}
    for key, ident in links.items():
        keys_of.setdefault(ident, []).append(key)
    # The AC1 IDs a new key or a new control adds are derived, not listed.
    fresh = p.AC1_NEW.keys() | {k for ks in p.AC1_CONTROLS_NEW.values() for k in ks}
    gained: set[str] = set()
    for ident, keys in keys_of.items():
        if set(keys) & fresh:
            if ident not in proved:
                refuse(f"{ident} gains AC1 IDs but carries no proof")
            gained.add(ident)
            tests = set(rows[ident]["proof"]["tests"]) | ac1_ids(catalogue, *keys)
            rows[ident]["proof"]["tests"] = sorted(tests)
        for key in keys:
            sentence = m.ac1_sentence(key, catalogue[key], release)
            if rows[ident]["note"].count(sentence) != 1:
                refuse(f"{ident}'s note does not hold AC1 {key}'s sentence once")
        tests = set(rows[ident]["proof"]["tests"])
        if missing := sorted(ac1_ids(catalogue, *keys) - tests):
            refuse(f"{ident} does not link its AC1 IDs: {missing}")

    _negatives(rows, proved)
    before = {row["id"]: row for row in rows_in}
    allowed = targets | changed | gained
    for ident, row in rows.items():
        was = copy.deepcopy(before[ident])
        if was.get("proof"):
            for k in p.VERSION_CHANGE:
                was["proof"][k] = header[k]
        if ident not in allowed and row != was:
            refuse(f"{ident} changed but is not a refresh target")
        if row["disposition"] != was["disposition"]:
            refuse(f"{ident}'s disposition changed")
    return result, allowed


def _negatives(rows: Mapping[str, Any], proved: set[str]) -> None:
    linked = {t for i in proved for t in rows[i]["proof"]["tests"]}
    declared = {
        **d.declared_negatives(),
        **c25m.r24.NEGATIVES,
        **c25m.r25.NEGATIVES,
        **c25m.p.NEGATIVES,
        **c.NEGATIVES,
        **p.NEGATIVES,
    }
    gone = (
        d.DROPPED.keys()
        | c25m.r24.DROPPED.keys()
        | c25m.r25.DROPPED.keys()
        | c25m.p.DROPPED.keys()
        | c.DROPPED.keys()
        | p.DROPPED.keys()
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
    diagnostics = set(p.DIAGNOSTICS)
    if bad := sorted(diagnostics - linked | diagnostics & (traced | negatives)):
        refuse(f"diagnostics not linked, or traced or declared otherwise: {bad}")
    negatives |= diagnostics
    for ident in proved:
        if not set(rows[ident]["proof"]["tests"]) - negatives:
            refuse(f"{ident} is proved by negative controls alone")
    unlinked = {
        **c25m.r24.UNLINKED,
        **c25m.r25.UNLINKED,
        **c25m.p.UNLINKED,
        **c.UNLINKED,
        **p.UNLINKED,
    }
    if bad_links := sorted(
        t
        for t in linked
        for u in unlinked
        if (t == u if "[" in u or "::" not in u else t.split("[")[0] == u)
        or ("::" not in u and t.startswith(u + "::"))
    ):
        refuse(f"IDs reviewed as not linkable are linked: {bad_links}")


def main(mode: str | None) -> None:
    if not Path(m.afterworlds.__file__).resolve().is_relative_to(m.SRC):
        refuse(f"afterworlds is imported from {m.afterworlds.__file__}")
    path = inv.INVENTORY_PATH
    read = path.read_bytes()
    base = json.loads(_git_show(path.relative_to(REPO).as_posix()))
    old_catalogue = json.loads(_git_show(m.AC1_JSON))["rows"]
    catalogue = json.loads((REPO / m.AC1_JSON).read_text("utf-8"))["rows"]
    membership = inv.generate_membership()
    result, touched = refresh(base, membership, old_catalogue, catalogue)
    text = inv.serialize_inventory(result)
    checked = json.loads(text)
    tests = inv.proof_tests(checked)
    print(
        "header",
        checked["header"]["adapter_version"],
        checked["header"]["manifest_version"],
        checked["header"]["representation_schema"],
    )
    print("rows touched", len(touched))
    for ident in sorted(touched):
        print("  ", ident)
    print("linked", len(tests), "| run", 0 if mode else len(tests), "| carried 0")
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
    baseline = inv.load_baseline(p.BASE)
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
        refuse(f"the {p.BASE} inventory passed against the new header")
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
        raise SystemExit("usage: refresh.py [--dry | --collect]")
    main(args[0] if args else None)
